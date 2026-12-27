"""How much tonight's likely defenders hold back three-point shooting.

Files on who guarded whom show which defenders allow fewer threes than their opponents usually
try. A formula guesses who will guard a player: those who play the most, and who usually guard
players of his kind. On past games, players made about 4% fewer threes against the toughest
third of defenders than against the easiest. Points, rebounds and assists did not get better
forecasts.
See docs/EXPERIMENTS.md.
"""

import numpy as np
import polars as pl

from nba_picks.model.history import Floats, past_sums

# League average and spread of the rates that describe what kind of player someone is.
KINDS = {
    "x_pts_rate": (0.458, 0.100),
    "x_ast_rate": (0.104, 0.041),
    "x_reb_rate": (0.184, 0.073),
    "x_fg3m_rate": (0.052, 0.024),
}
BIG = 1.2  # how much a step from guard to forward to center counts, on the same scale
POSSESSIONS_A_MINUTE = 2.02
HALF_LIFE, CARRY = 20.0, 0.6
# Pull a defender's record toward average, as if he had also faced this much ordinary play.
USUAL_THREES, USUAL_POSSESSIONS = 70.0, 100.0
CLOSENESS = 4.0


def defender_threes(rows: pl.DataFrame, matchups: pl.DataFrame) -> Floats:
    """For each row, threes his likely defenders allow: 0 is usual, -0.1 is 10% fewer tries."""
    if matchups.is_empty():
        return np.zeros(len(rows))
    kinds = [f"kind_{i}" for i in range(len(KINDS) + 1)]
    known = rows.select(
        "game_id", "game_date", "season", "player_id", "team_id",
        "x_fg3a_rate", "x_minutes_in_role",
        *[
            ((pl.col(name) - middle) / spread).clip(-3, 3).alias(kind)
            for kind, (name, (middle, spread)) in zip(kinds, KINDS.items(), strict=False)
        ],
        (BIG * (pl.col("group").cast(pl.Float64) - 1)).alias(kinds[-1]),
    )  # fmt: skip
    # What each defender faced and allowed in each game.
    faced = (
        matchups.join(
            known.select("game_id", "player_id", "x_fg3a_rate", *kinds),
            on=["game_id", "player_id"],
        )
        .group_by("game_id", player_id=pl.col("defender_id"))
        .agg(
            pl.col("possessions").sum(),
            pl.col("threes_tried").sum().cast(pl.Float64),
            (pl.col("x_fg3a_rate") * pl.col("possessions") / POSSESSIONS_A_MINUTE)
            .sum()
            .alias("threes_expected"),
            *[(pl.col(kind) * pl.col("possessions")).sum() for kind in kinds],
        )
    )
    columns = ["possessions", "threes_tried", "threes_expected", *kinds]
    values = (
        known.select("game_id", "player_id")
        .join(faced, on=["game_id", "player_id"], how="left", maintain_order="left")
        .select(columns)
        .fill_null(0.0)
        .to_numpy()
    )
    player, day, season = (
        known[c].cast(pl.Int64).to_numpy() for c in ("player_id", "game_date", "season")
    )
    past = past_sums(player, day, season, values, HALF_LIFE, CARRY)
    # Before he has a record, a defender is expected to guard players somewhat like himself.
    own = known.select(kinds).to_numpy() / 2
    usual_foe = (past[:, 3:] + USUAL_POSSESSIONS * own) / (past[:, :1] + USUAL_POSSESSIONS)
    defenders = known.select(
        "game_id",
        defense_id=pl.col("team_id"),
        weight=pl.col("x_minutes_in_role"),
        allows=pl.Series((past[:, 1] - past[:, 2]) / (past[:, 2] + USUAL_THREES)),
        **{f"foe_{kind}": pl.Series(usual_foe[:, i]) for i, kind in enumerate(kinds)},
    )
    distance = pl.sum_horizontal([(pl.col(kind) - pl.col(f"foe_{kind}")) ** 2 for kind in kinds])
    weight = pl.col("weight") * (-distance / CLOSENESS).exp()
    result = (
        known.select("game_id", "player_id", "team_id", *kinds)
        .join(defenders, on="game_id")
        .filter(pl.col("team_id") != pl.col("defense_id"))
        .group_by("game_id", "player_id")
        .agg(allows=(weight * pl.col("allows")).sum() / weight.sum())
    )
    return (
        known.select("game_id", "player_id")
        .join(result, on=["game_id", "player_id"], how="left", maintain_order="left")["allows"]
        .fill_nan(None)
        .fill_null(0.0)
        .to_numpy()
    )
