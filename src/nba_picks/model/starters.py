"""Each player's chance to be in the starting five, until his team names it.

Teams confirm their five about half an hour before the game. Until then the app does not know
who gets a starter's minutes. It learns from past games how fives follow from earlier fives and
from who is missing. Tested in docs/EXPERIMENTS.md, "Not knowing the starting five".
"""

import lightgbm as lgb
import numpy as np
import polars as pl

from nba_picks.model.features import AVAILABLE, GROUPS
from nba_picks.model.history import Floats

SEASONS = 4  # that it learns from, with the present one
ROUNDS = 200
SETTINGS = {
    "objective": "binary",
    "learning_rate": 0.06,
    "num_leaves": 15,
    "min_data_in_leaf": 100,
    "max_bin": 63,
    "verbosity": -1,
    "deterministic": True,
    "force_row_wise": True,
}
SIDE = ["game_id", "team_id"]
FACTORS = [
    "last", "last_2", "last_3", "lately", "season_share", "minutes_lately", "last_minutes",
    "missed", "in_last_five", "last_five_here", "rank_lately", "rank_season", "rank_minutes",
    "group", "last_five_group", "season_group", "season_team", "game_number",
]  # fmt: skip


def habits(box: pl.DataFrame) -> pl.DataFrame:
    """What was known before each game about who would start, for everyone available."""
    team_games = (
        box.select("team_id", "game_id", "game_date", "season")
        .unique(SIDE)
        .sort("team_id", "game_date")
        .with_columns(game_number=pl.int_range(pl.len()).over("team_id", "season").cast(pl.Float64))
    )
    same = ["player_id", "team_id", "season"]
    started = pl.col("starter").fill_null(False).cast(pl.Float64)
    before = started.shift(1)
    rows = (
        box.filter(AVAILABLE)
        .join(team_games.select(*SIDE, "game_number"), on=SIDE)
        .sort("player_id", "game_date", "game_id")
        .with_columns(
            last=before.over(same),
            last_2=started.shift(2).over(same),
            last_3=started.shift(3).over(same),
            lately=before.ewm_mean(half_life=4).over(same),
            season_share=before.ewm_mean(half_life=15).over(same),
            minutes_lately=pl.col("minutes").shift(1).ewm_mean(half_life=5).over(same),
            last_minutes=pl.col("minutes").shift(1).over(same),
            missed=pl.col("game_number") - pl.col("game_number").shift(1).over(same),
            group=pl.col("position").replace_strict(GROUPS, default=1, return_dtype=pl.Float64),
        )
        .filter(pl.col("last").is_not_null())
    )

    def rank(name: str) -> pl.Expr:
        return pl.col(name).rank("ordinal", descending=True).over(SIDE).cast(pl.Float64)

    rows = rows.with_columns(
        in_last_five=pl.col("last") * (pl.col("missed") == 1),
        rank_lately=rank("lately"),
        rank_season=rank("season_share"),
        rank_minutes=rank("minutes_lately"),
        season_group=pl.col("season_share").sum().over([*SIDE, "group"]),
        season_team=pl.col("season_share").sum().over(SIDE),
    )
    return rows.with_columns(
        last_five_here=pl.col("in_last_five").sum().over(SIDE),
        last_five_group=pl.col("in_last_five").sum().over([*SIDE, "group"]),
    )


def _numbers(rows: pl.DataFrame) -> Floats:
    return rows.select(pl.col(FACTORS).cast(pl.Float64)).to_numpy()


def chances(box: pl.DataFrame, coming: pl.DataFrame, threads: int = 1) -> pl.DataFrame:
    """The chance to start for everyone in `coming`, learned from the games in `box`.

    Someone who has not played for his team this season gets no chance.
    """
    recent = box.filter(pl.col("season") > box["season"].max() - SEASONS)  # type: ignore[operator]
    rows = habits(pl.concat([recent, coming]))
    ahead = pl.col("game_id").is_in(coming["game_id"].unique().to_list())
    five = pl.col("starter").fill_null(False).sum().over(SIDE) >= 4
    past, now = rows.filter(~ahead & five & (pl.col("game_number") >= 3)), rows.filter(ahead)
    if past["starter"].n_unique() < 2 or now.is_empty():
        guess = pl.col("last") if "last" in now.columns else pl.lit(0.0)
        return now.select("game_id", "player_id", start=guess)
    model = lgb.train(
        {**SETTINGS, "num_threads": threads},
        lgb.Dataset(_numbers(past), past["starter"].cast(pl.Float64).to_numpy()),
        ROUNDS,
    )
    found = np.asarray(model.predict(_numbers(now)), dtype=float)
    return now.select("game_id", "player_id", start=pl.Series(found))
