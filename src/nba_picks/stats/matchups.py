"""Who guarded whom in each past game.

The files come from the same project as the other stats, but were first published by NBA.com,
whose terms do not allow use for gambling. The owner chose to use them for himself only. They
must go before anyone else uses the app: set MATCHUPS=false, and delete this file later. The
app works without them, and any problem with them only skips the update.
"""

import logging
import shutil
from pathlib import Path

import httpx
import polars as pl

from nba_picks.stats import hoopr
from nba_picks.stats.names import plain_name
from nba_picks.stats.tables import table_path

log = logging.getLogger(__name__)

# Team codes that differ from the other stats files.
CODES = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}
EMPTY = pl.DataFrame(
    schema={
        "game_id": pl.Int64, "player_id": pl.Int64, "defender_id": pl.Int64,
        "possessions": pl.Float64, "threes_tried": pl.Int32,
    }
)  # fmt: skip


def refresh(data_dir: Path, seasons: list[int], current: int) -> None:
    """Fetch this season again, and past seasons once."""
    with hoopr.client() as client:
        for season in seasons:
            path = table_path(data_dir, "matchups", season)
            if season != current and path.exists():
                continue
            try:
                pairs, games = (
                    pl.scan_parquet(hoopr.download(client, data_dir, name, season))
                    for name in hoopr.MATCHUPS
                )
                box = pl.read_parquet(table_path(data_dir, "player_games", season))
                table = build(pairs, games, box)
            except (httpx.HTTPError, pl.exceptions.PolarsError, OSError, ValueError) as error:
                log.warning("no matchups for season %s: %s", season, type(error).__name__)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            table.write_parquet(path)


def remove(data_dir: Path) -> None:
    """Forget the files, and the saved model that learned from them."""
    tables = table_path(data_dir, "matchups", 0).parent
    if not tables.exists():
        return
    raw = [hoopr.raw_path(data_dir, name, 0).parent for name in hoopr.MATCHUPS]
    for folder in (*raw, tables, data_dir / "models"):
        shutil.rmtree(folder, ignore_errors=True)
    log.info("matchup files are off: removed them, and the model learns again without them")


def build(raw: pl.LazyFrame, schedule: pl.LazyFrame, box: pl.DataFrame) -> pl.DataFrame:
    """One row per attacker and defender per game, with the ids the other tables use."""
    games = (
        schedule.select(
            theirs=pl.col("game_id").cast(pl.String),
            game_date=pl.col("game_date").str.to_date(),
            team=pl.col("home_team_abbreviation").replace(CODES),
        )
        .collect()
        .join(
            box.filter("is_home").select("game_id", "game_date", "team").unique(),
            on=["game_date", "team"],
        )
        .select("theirs", "game_id")
    )
    people = box.select(
        "game_id",
        "player_id",
        name=pl.col("player_name").map_elements(plain_name, return_dtype=pl.String),
    ).unique(["game_id", "name"], keep="none")

    def named(side: str) -> pl.Expr:
        full = pl.concat_str(f"{side}_first_name", f"{side}_family_name", separator=" ")
        return full.map_elements(plain_name, return_dtype=pl.String)

    pairs = (
        raw.select(
            theirs=pl.col("game_id").cast(pl.String),
            attacker=named("off"),
            defender=named("def"),
            possessions=pl.col("partial_possessions").cast(pl.Float64),
            threes_tried=pl.col("matchup_three_pointers_attempted").cast(pl.Int32),
        )
        .collect()
        .join(games, on="theirs")
    )
    return (
        pairs.join(people, left_on=["game_id", "attacker"], right_on=["game_id", "name"])
        .join(
            people.rename({"player_id": "defender_id"}),
            left_on=["game_id", "defender"],
            right_on=["game_id", "name"],
        )
        .select(EMPTY.columns)
        .drop_nulls()
        .sort("game_id", "player_id", "defender_id")
    )


def load(data_dir: Path, seasons: list[int]) -> pl.DataFrame:
    """Every pair on file. Empty without the files, and the model then leaves the factor out."""
    paths = [table_path(data_dir, "matchups", season) for season in seasons]
    return pl.concat([EMPTY, *[pl.read_parquet(path) for path in paths if path.exists()]])
