"""Checks that must pass before a season's tables are used."""

from dataclasses import dataclass
from datetime import date, timedelta

import polars as pl


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


def _share(frame: pl.DataFrame, condition: pl.Expr) -> float:
    return float(frame.select(condition.fill_null(False).mean()).item() or 0.0)


def check_season(
    tables: dict[str, pl.DataFrame], today: date, max_missing_share: float = 0.005
) -> list[Check]:
    games, shots, schedule = tables["player_games"], tables["shots"], tables["schedule"]
    checks = []

    duplicates = games.height - games.unique(["game_id", "player_id"]).height
    checks.append(Check("no duplicate player rows", duplicates == 0, f"{duplicates} duplicates"))

    team_games = games.group_by("game_id", "team_id").agg(pl.col("complete").first())
    complete = _share(team_games, pl.col("complete"))
    dropped = team_games.height - int(team_games.get_column("complete").sum())
    detail = f"{complete:.2%} ({dropped} team games flagged incomplete)"
    checks.append(Check("players add up to team points and minutes", complete >= 0.99, detail))

    sides = games.group_by("game_id").agg(pl.col("team_id").n_unique().alias("n"))
    both = _share(sides, pl.col("n") == 2)
    checks.append(Check("both teams present", both == 1.0, f"{both:.2%}"))

    # Five players are on court, so a team's plus-minus adds up to five times its margin.
    margins = games.group_by("game_id", "team_id").agg(
        (pl.col("plus_minus").sum() / 5).alias("on_court"),
        (pl.col("team_score") - pl.col("opponent_score")).first().alias("margin"),
    )
    agree = _share(margins, (pl.col("on_court") - pl.col("margin")).abs() <= 1)
    checks.append(Check("plus-minus adds up to the margin", agree >= 0.98, f"{agree:.2%}"))

    # Yesterday's games may not be published yet, so allow one day of delay.
    due = schedule.filter(pl.col("completed") & (pl.col("game_date") < today - timedelta(days=1)))
    for name, table in (("box scores", games), ("shots", shots)):
        missing = due.join(table.select("game_id").unique(), on="game_id", how="anti").height
        ok = due.height > 0 and missing <= due.height * max_missing_share
        checks.append(Check(f"{name} for finished games", ok, f"{missing} of {due.height} missing"))

    located = _share(shots, pl.col("distance").is_not_null() & pl.col("player_id").is_not_null())
    checks.append(Check("shots have shooter and distance", located >= 0.99, f"{located:.2%}"))

    # Since 2025-26, missed end-of-period heaves do not count against the player.
    counted = shots.filter(pl.col("heave").fill_null(False).not_() | pl.col("made"))
    per_player = counted.group_by("game_id", "player_id").agg(
        pl.len().alias("shots"), pl.col("is_three").sum().alias("threes")
    )
    compared = games.filter(pl.col("fga") > 0).join(
        per_player, on=["game_id", "player_id"], how="left"
    )
    threes = _share(compared, (pl.col("threes").cast(pl.Int32) - pl.col("fg3a")).abs() <= 1)
    checks.append(Check("threes agree with box score", threes >= 0.98, f"{threes:.2%} within one"))
    close = _share(compared, (pl.col("shots").cast(pl.Int32) - pl.col("fga")).abs() <= 1)
    checks.append(Check("shot log agrees with box score", close >= 0.98, f"{close:.2%} within one"))
    return checks


def stale_days(schedule: pl.DataFrame, today: date) -> int:
    """Days between the last finished game on file and the last one scheduled before today."""
    before = schedule.filter(pl.col("game_date") < today)
    last_due = before.get_column("game_date").max()
    last_done = before.filter(pl.col("completed")).get_column("game_date").max()
    if not isinstance(last_due, date) or not isinstance(last_done, date):
        return 0
    return (last_due - last_done).days
