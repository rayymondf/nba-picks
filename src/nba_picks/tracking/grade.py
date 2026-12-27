"""Settle logged picks from box scores, and find the price each bet closed at."""

from datetime import datetime, timedelta
from typing import Any

import polars as pl

from nba_picks.model.features import with_combos
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import american_to_decimal, fair_chances
from nba_picks.rating.board import OPPOSITE
from nba_picks.rating.judge import STAT_OF
from nba_picks.storage.database import Connection, stamp, transaction

# A price last seen longer than this before tip-off is not a closing price.
CLOSE_WINDOW = timedelta(minutes=30)


# Results from the night itself, and the league's own corrections, are checked again this long.
RECHECK = timedelta(days=3)


def grade(connection: Connection, box: pl.DataFrame, now: datetime, early: bool = False) -> int:
    """Grade every pick whose game is in the box scores. Returns how many were settled.

    An `early` box may not name everyone, so a missing player waits for the full box scores.
    Those also correct what was settled in the last few days.
    """
    cursor = connection.execute(
        "SELECT id, game_id, market, side, line, player_id, commence_time, source, region, "
        "event_id, feed_player, book, graded_at, actual, result FROM picks "
        "WHERE graded_at IS NULL OR (NOT ? AND commence_time > ?)",
        [early, stamp(now - RECHECK)],
    )
    names = [column[0] for column in cursor.description]
    open_picks = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    box = with_combos(box)
    games = {
        key[0]: rows
        for key, rows in box.filter(
            pl.col("game_id").is_in({pick["game_id"] for pick in open_picks})
        ).group_by("game_id")
    }
    settled = 0
    with transaction(connection):
        for pick in open_picks:
            rows = games.get(pick["game_id"])
            if rows is None:
                continue
            actual, result = settle(pick, rows)
            if early and result == "void":
                continue
            if pick["graded_at"]:
                if (actual, result) != (pick["actual"], pick["result"]):
                    connection.execute(
                        "UPDATE picks SET actual = ?, result = ? WHERE id = ?",
                        [actual, result, pick["id"]],
                    )
                continue
            line, price, chance = closing(connection, pick)
            connection.execute(
                "UPDATE picks SET graded_at = ?, actual = ?, result = ?, closing_line = ?, "
                "closing_price = ?, closing_chance = ? WHERE id = ?",
                [stamp(now), actual, result, line, price, chance, pick["id"]],
            )
            settled += 1
    return settled


def settle(pick: dict[str, Any], rows: pl.DataFrame) -> tuple[float | None, str]:
    """The number the bet was about, and how the bet ended."""
    market, side = Market(pick["market"]), Side(pick["side"])
    if market in STAT_OF:
        played = rows.filter((pl.col("player_id") == pick["player_id"]) & (pl.col("minutes") > 0))
        if played.is_empty():
            return None, "void"
        actual = float(played.item(0, STAT_OF[market]))
        over = actual - pick["line"]
    else:
        home = rows.filter(pl.col("is_home")).row(0, named=True)
        scored, allowed = home["team_score"], home["opponent_score"]
        points = {
            Market.TOTAL: scored + allowed, Market.HOME_TOTAL: scored, Market.AWAY_TOTAL: allowed,
        }  # fmt: skip
        if market in points:
            actual = float(points[market])
            over = actual - pick["line"]
        else:
            actual = float(scored - allowed)
            own = actual if side is Side.HOME else -actual
            over = own + (pick["line"] or 0)
            return actual, _word(over)
    return actual, _word(over if side is Side.OVER else -over)


def _word(ahead: float) -> str:
    return "won" if ahead > 0 else "lost" if ahead < 0 else "tie"


def closing(
    connection: Connection, pick: dict[str, Any]
) -> tuple[float | None, float | None, float | None]:
    """The last line, price and margin-free chance offered before tip-off, if still up then."""
    start = datetime.fromisoformat(pick["commence_time"])

    def last(side: Side) -> tuple[float | None, int] | None:
        row = connection.execute(
            "SELECT line, american, min(last_polled, seen_at) FROM odds_quotes "
            "WHERE NOT suspended AND source = ? AND region = ? AND event_id = ? "
            "AND book = ? AND market = ? AND side = ? AND player = ? "
            "AND first_polled < ? ORDER BY id DESC LIMIT 1",
            [
                pick["source"], pick["region"], pick["event_id"], pick["book"], pick["market"],
                side.value, pick["feed_player"], stamp(start),
            ],
        ).fetchone()  # fmt: skip
        if row is None or datetime.fromisoformat(row[2]) < start - CLOSE_WINDOW:
            return None
        return row[0], row[1]

    def last_extra(side: Side) -> tuple[float | None, int] | None:
        """The price of this exact line, if the book's main line has moved away from it."""
        row = connection.execute(
            "SELECT line, american, min(last_polled, seen_at) FROM extra_lines "
            "WHERE source = ? AND region = ? AND event_id = ? AND book = ? AND market = ? "
            "AND side = ? AND player = ? AND line = ?",
            [
                pick["source"], pick["region"], pick["event_id"], pick["book"], pick["market"],
                side.value, pick["feed_player"], pick["line"],
            ],
        ).fetchone()  # fmt: skip
        if row is None or datetime.fromisoformat(row[2]) < start - CLOSE_WINDOW:
            return None
        return row[0], row[1]

    side, market = Side(pick["side"]), Market(pick["market"])
    ours, theirs = last(side), last(OPPOSITE[side])
    if market in STAT_OF and (ours is None or ours[0] != pick["line"]):
        exact = last_extra(side)
        if exact:
            ours, theirs = exact, last_extra(OPPOSITE[side])
    if ours is None:
        return None, None, None
    line, price = ours[0], american_to_decimal(ours[1])
    if theirs is None:
        return line, price, None
    matching = theirs[0] if market is not Market.SPREAD or theirs[0] is None else -theirs[0]
    if matching != line:
        return line, price, None
    return line, price, fair_chances([price, american_to_decimal(theirs[1])])[0]
