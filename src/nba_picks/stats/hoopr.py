"""Download hoopR's published NBA files.

A season is labelled by the year it ends in: 2027 is the 2026-27 season.
"""

import hashlib
import json
import logging
import os
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import polars as pl

from nba_picks.files import replacing

log = logging.getLogger(__name__)

BASE_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
DATASETS = {
    "player_box": "espn_nba_player_boxscores/player_box_{season}.parquet",
    "play_by_play": "espn_nba_pbp/play_by_play_{season}.parquet",
    "schedule": "espn_nba_schedules/nba_schedule_{season}.parquet",
}
# Used by matchups.py only. The app works without them.
MATCHUPS = {
    "matchups": "nba_stats_game_matchups/game_matchups_{season}.parquet",
    "matchup_games": "nba_stats_schedules/nba_schedule_{season}.parquet",
}


def current_season(today: date) -> int:
    """The season being played, or the one just finished during the summer."""
    return today.year + 1 if today.month >= 10 else today.year


def raw_path(data_dir: Path, dataset: str, season: int) -> Path:
    return data_dir / "raw" / dataset / f"{season}.parquet"


def client() -> httpx.Client:
    transport = httpx.HTTPTransport(retries=3)
    return httpx.Client(transport=transport, follow_redirects=True, timeout=120)


def download(client: httpx.Client, data_dir: Path, dataset: str, season: int) -> Path:
    """Fetch one file. The old copy is replaced only once the new one opens cleanly."""
    path = raw_path(data_dir, dataset, season)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".partial")
    url = f"{BASE_URL}/{(DATASETS | MATCHUPS)[dataset].format(season=season)}"
    digest = hashlib.sha256()
    with client.stream("GET", url) as response:
        response.raise_for_status()
        edition = response.headers.get("etag")
        with temporary.open("wb") as out:
            for chunk in response.iter_bytes():
                out.write(chunk)
                digest.update(chunk)
    rows = pl.scan_parquet(temporary).select(pl.len()).collect().item()
    if rows == 0:
        temporary.unlink()
        raise ValueError(f"{dataset} {season} downloaded with no rows")
    os.replace(temporary, path)
    about = {
        "url": url,
        "etag": edition,
        "fetched_at": datetime.now(UTC).isoformat(),
        "sha256": digest.hexdigest(),
        "rows": rows,
    }
    with replacing(path.with_suffix(".json")) as draft:
        draft.write_text(json.dumps(about, indent=2))
    log.info("downloaded %s %s (%s rows)", dataset, season, rows)
    return path


def has_news(client: httpx.Client, data_dir: Path, season: int) -> bool:
    """Whether the season's files were published again since we last fetched them.

    The schedule is the last of the three to appear. This asks for its label only, which is
    light enough to do every other minute.
    """
    saved = raw_path(data_dir, "schedule", season).with_suffix(".json")
    if not saved.exists():
        return True
    response = client.head(f"{BASE_URL}/{DATASETS['schedule'].format(season=season)}")
    response.raise_for_status()
    label = response.headers.get("etag")
    return label is None or label != json.loads(saved.read_text()).get("etag")


def update(data_dir: Path, seasons: list[int], current: int) -> None:
    """Refresh the current season; fetch past seasons only if they are missing."""
    with client() as connection:
        for season in seasons:
            for dataset in DATASETS:
                if season != current and raw_path(data_dir, dataset, season).exists():
                    continue
                try:
                    download(connection, data_dir, dataset, season)
                except httpx.HTTPStatusError as error:
                    # A new season's files appear some days after it starts.
                    if season != current or error.response.status_code != 404:
                        raise
                    log.warning("%s for season %s is not published yet", dataset, season)
