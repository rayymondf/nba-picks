"""Which facts push a forecast up or down, in words a person can check."""

import re

import polars as pl

from nba_picks.model.features import STATS

# Each feature belongs to the first group whose pattern it matches.
GROUPS = {
    "Teammates out": r"x_own_out_|x_out_same_group|x_crowd_|x_minutes_rank",
    "Opponents out": r"x_opp_out_",
    "Past games against this opponent": r"x_.*_vs_opponent$",
    "Who will guard him": r"defender_threes$",
    "Opponent's defence": (
        r"x_opp_allows_|x_opp_defense|x_.*_vs_(defense|position)$|x_matchup_fit|x_facing_"
    ),
    "Pace and shooting": r"x_(own|opp)_pace|x_game_pace|x_chances_|x_set_up",
    "Rest and workload": (
        r"x_(own|opp)_(rest|busy|travel|clock_shift|altitude)"
        r"|x_minutes_(4|7|14)_days|x_minutes_last_game|x_days_off"
    ),
    "Home or away": r"x_home$",
    "Game balance": r"x_strength_gap|x_mismatch|x_(own|opp)_(win_rate|offense|defense)",
    "Tip time and stage": r"x_own_(hour|national_tv|game_number)|x_opp_game_number|x_playoffs",
}


def swaps(rows: pl.DataFrame, typical: dict[str, float]) -> dict[str, pl.DataFrame]:
    """Copies of `rows`, each with one group of factors set to what is usual.

    The usual value is the league average, except for recent form, which is compared with
    the player's own longer record.
    """
    left = set(typical)
    result = {
        "Recent form": rows.with_columns(
            pl.col("x_minutes_season").alias("x_minutes_now"),
            pl.col("x_minutes_season").alias("x_minutes_recent"),
            *[
                pl.col(f"x_{stat}_rate_80").alias(f"x_{stat}_rate_{memory}")
                for stat in (*STATS, "fga")
                for memory in ("recent", "10")
            ],
        )
    }
    if "shown_steals" in rows.columns:
        nothing = [pl.lit(0.0).alias(name) for name in ("shown_minutes", "shown_steals")]
        result["Recent deflections"] = rows.with_columns(nothing)
    for name, pattern in GROUPS.items():
        members = sorted(feature for feature in left if re.match(pattern, feature))
        left -= set(members)
        result[name] = rows.with_columns([pl.lit(typical[m]).alias(m) for m in members])
    return result
