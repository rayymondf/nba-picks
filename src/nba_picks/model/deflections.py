"""Steals, read from how many passes a player gets a hand on.

A defender deflects about two passes for each steal, so deflections show sooner than
steals who is really good at it. The forecast moves part of the way toward the number of steals
that a player's recent deflections usually bring.
See docs/EXPERIMENTS.md.
"""

from datetime import date

import numpy as np
import polars as pl

from nba_picks.model.history import Floats

SHARE = 0.3  # how far to go; the best on past games was 0.34, give or take 0.06
HALF_LIFE = 12.0  # games
USUAL_MINUTES = 60.0  # lean on our own forecast as if it were this much playing time
# The average on past games, so that all steals forecasts together stay the same.
AVERAGE = -0.03


def recent_deflections(box: pl.DataFrame, details: pl.DataFrame, day: date) -> pl.DataFrame:
    """Each player's minutes on record before `day`, and the steals his deflections stand for."""
    ago = pl.int_range(pl.len()).over("player_id")
    counts = ["minutes", "deflections", "stl"]
    record = (
        details.select("game_id", "player_id", "deflections")
        .join(
            box.select("game_id", "player_id", "game_date", "minutes", "stl"),
            on=["game_id", "player_id"],
        )
        .filter(pl.col("game_date") < day)
        .sort("game_date", descending=True)
    )
    all_steals, all_deflections = record["stl"].sum(), record["deflections"].sum()
    return (
        record.with_columns(weight=0.5 ** (ago / HALF_LIFE))
        .group_by("player_id")
        .agg([(pl.col(name) * pl.col("weight")).sum() for name in counts])
        .select(
            "player_id",
            shown_minutes=pl.col("minutes").cast(pl.Float64),
            shown_steals=pl.col("deflections") * all_steals / max(all_deflections, 1),
        )
    )


def steals_factor(rows: pl.DataFrame, steals: Floats, minutes: Floats) -> Floats:
    """What to multiply the steals forecast by. 1 without any deflections on record."""
    rate = steals / minutes
    shown = rows["shown_minutes"].to_numpy()
    usual = rate * USUAL_MINUTES
    seen = (rows["shown_steals"].to_numpy() + usual) / (rate * shown + usual)
    result: Floats = np.where(
        shown > 0, np.exp(SHARE * (np.clip(np.log(seen), -1, 1) - AVERAGE)), 1.0
    )
    return result
