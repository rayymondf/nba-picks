"""What players did that a box score leaves out, such as deflections and passes.

PropLine counts these for each game of the last two seasons. One request gets one game, so the
newest games come first and older ones follow when there are requests to spare. Everything
works without them.
"""

from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

from nba_picks.stats.names import nickname, plain_name
from nba_picks.stats.tables import load, table_path

# Only deflections are used so far. The others are kept to be tested again on more games.
KEPT = [
    "deflections", "contested_shots_2pt", "potential_assists", "passes", "touches", "drives",
    "reb_chances", "catch_shoot_fg3a",
]  # fmt: skip
EMPTY = pl.DataFrame(
    schema={"game_id": pl.Int64, "player_id": pl.Int64, **dict.fromkeys(KEPT, pl.Float64)}
)


def folder(data_dir: Path, season: int) -> Path:
    """One small file per game, so that adding a game never disturbs a forecast being made."""
    return table_path(data_dir, "details", season).with_suffix("")


def read(data_dir: Path, season: int) -> pl.DataFrame:
    files = sorted(folder(data_dir, season).glob("*.parquet"))
    return pl.read_parquet(files) if files else EMPTY


def add(data_dir: Path, season: int, game: int, rows: pl.DataFrame) -> None:
    place = folder(data_dir, season)
    place.mkdir(parents=True, exist_ok=True)
    unfinished = place / f"{game}.new"
    rows.write_parquet(unfinished)
    unfinished.replace(place / f"{game}.parquet")


def missing(data_dir: Path, season: int) -> pl.DataFrame:
    """Finished games without details, newest first."""
    schedule = load(data_dir, "schedule", [season]).select("game_id", "home_name", "away_name")
    played = load(data_dir, "player_games", [season]).select("game_id", "game_date").unique()
    known = [int(file.stem) for file in folder(data_dir, season).glob("*.parquet")]
    return (
        played.filter(pl.col("game_id").is_in(known).not_())
        .join(schedule, on="game_id")
        .sort("game_date", "game_id", descending=True)
    )


def event_ids(scores: list[dict[str, Any]]) -> dict[tuple[date, str], str]:
    """The feed's number for each finished game, by day in the East and home team."""
    eastern = ZoneInfo("America/New_York")
    return {
        (
            datetime.fromisoformat(game["commence_time"]).astimezone(eastern).date(),
            nickname(game["home_team"]),
        ): str(game["id"])
        for game in scores
        if game["status"] == "final"
    }


def build(payload: Any, game: int, box: pl.DataFrame) -> pl.DataFrame:
    """One row per player of the game. Empty while the details are not published."""
    people = {
        plain_name(name): player
        for player, name in box.filter(pl.col("game_id") == game)
        .select("player_id", "player_name")
        .iter_rows()
    }
    found: dict[int, dict[str, float]] = {}
    for row in payload["stats"]:
        player = people.get(plain_name(row["player_name"] or ""))
        if player and row["stat_type"] in KEPT and row["stat_value"] is not None:
            found.setdefault(player, {})[row["stat_type"]] = float(row["stat_value"])
    rows = [
        {"game_id": game, "player_id": player, **counts}
        for player, counts in found.items()
        if "deflections" in counts
    ]
    return pl.DataFrame(rows, schema=EMPTY.schema)
