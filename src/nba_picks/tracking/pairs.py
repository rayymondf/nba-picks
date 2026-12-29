"""Follow every pair of "Both sides" on real nights, apart from the picks.

A pair is saved when it is first seen, looked at again a few minutes later, and settled after the
game. What it earned is counted as if the second bet was placed at that later look, because nobody
can place two bets at the same moment.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import sqrt
from typing import Any

import polars as pl

from nba_picks.model.features import with_combos
from nba_picks.odds.models import Market, Side
from nba_picks.rating.board import Board
from nba_picks.rating.both import WITH_LISTS, Pair
from nba_picks.rating.judge import STAT_OF, Bet
from nba_picks.storage.database import Connection, stamp, transaction
from nba_picks.tracking.grade import RECHECK

WORTH_IT = 0.01  # a smaller profit is gone when one price moves a cent or two
TOO_GOOD = 0.15  # from here on one of the prices is a mistake
LATER = timedelta(minutes=5)
# When the app was closed or prices came late, nobody knows what the second bet would have paid.
TOO_LATE = timedelta(minutes=30)
BEFORE_TIP_OFF = timedelta(minutes=10)  # closer to the game there is no time for a second look
FEWEST_GAMES = 5  # to say anything about luck


def save_pairs(
    connection: Connection,
    day: str,
    board: Board,
    pairs: Iterable[Pair],
    names: Mapping[int, str],
    now: datetime,
) -> int:
    """Write down every pair worth taking that was not seen before."""
    saved = 0
    with transaction(connection):
        for pair in pairs:
            over, under = pair.over, pair.under
            origin = board.origins[over.bet, over.offer.book]
            if not WORTH_IT <= pair.profit < TOO_GOOD:
                continue
            if origin.commence_time - now < BEFORE_TIP_OFF:
                continue
            row = {
                "found_at": stamp(now),
                "day": day,
                "commence_time": stamp(origin.commence_time),
                "event_id": origin.event_id,
                "game_id": over.bet.game_id,
                "market": over.bet.market.value,
                "player_id": over.bet.player_id,
                "player": names[over.bet.player_id or 0],
                "feed_player": origin.player,
                "over_book": over.offer.book,
                "over_line": over.bet.line,
                "over_price": over.offer.price,
                "over_main": origin.main,
                "under_book": under.offer.book,
                "under_line": under.bet.line,
                "under_price": under.offer.price,
                "profit": pair.profit,
            }
            saved += connection.execute(
                f"INSERT OR IGNORE INTO pairs ({', '.join(row)}) "
                f"VALUES ({', '.join('?' * len(row))})",
                list(row.values()),
            ).rowcount
    return saved


def look_again(connection: Connection, board: Board, now: datetime) -> int:
    """Read both prices once more, some minutes after a pair was found.

    Only what the sportsbooks said after that counts. An older price would look as if it stood.
    """
    waiting = connection.execute(
        "SELECT id, found_at, game_id, market, player_id, over_book, over_line, under_book, "
        "under_line FROM pairs WHERE checked_at IS NULL AND commence_time > ? "
        "AND found_at BETWEEN ? AND ?",
        [stamp(now), stamp(now - TOO_LATE), stamp(now - LATER)],
    ).fetchall()
    on_board = {bet.game_id for bet in board.offers}
    rows = []
    for number, found_at, game, market, player, *halves in waiting:
        if game not in on_board:
            continue  # it is on the board of another day
        offers = [
            board.offers.get(bet, {}).get(book)
            for book, bet in (
                (halves[0], Bet(game, Market(market), Side.OVER, halves[1], player)),
                (halves[2], Bet(game, Market(market), Side.UNDER, halves[3], player)),
            )
        ]
        minutes = (board.now - datetime.fromisoformat(found_at)).total_seconds() / 60
        if any(offer and (offer.age_minutes or 0) >= minutes for offer in offers):
            continue
        rows.append([stamp(now), *[offer and offer.price for offer in offers], number])
    with transaction(connection):
        connection.executemany(
            "UPDATE pairs SET checked_at = ?, over_later = ?, under_later = ? WHERE id = ?", rows
        )
    return len(rows)


def grade_pairs(
    connection: Connection, box: pl.DataFrame, now: datetime, early: bool = False
) -> int:
    """Fill in the player's number. Works like `grade`: the full box score corrects an early one."""
    waiting = connection.execute(
        "SELECT id, game_id, player_id, market, graded_at, actual FROM pairs "
        "WHERE graded_at IS NULL OR (NOT ? AND commence_time > ?)",
        [early, stamp(now - RECHECK)],
    ).fetchall()
    finished = set(box["game_id"].to_list())
    played = with_combos(box.filter(pl.col("minutes") > 0))
    results = {
        (row["game_id"], row["player_id"]): row
        for row in played.select("game_id", "player_id", *STAT_OF.values()).iter_rows(named=True)
    }
    rows, new = [], 0
    for number, game, player, market, graded, before in waiting:
        result = results.get((game, player))
        if game not in finished or (early and result is None):
            continue
        actual = None if result is None else float(result[STAT_OF[Market(market)]])
        if graded is None or actual != before:
            rows.append([actual, stamp(now), number])
            new += graded is None
    with transaction(connection):
        connection.executemany("UPDATE pairs SET actual = ?, graded_at = ? WHERE id = ?", rows)
    return new


def _back(price: float, ahead: float) -> float:
    """What one dollar brings back: the full price, the dollar itself in a tie, or nothing."""
    return price if ahead > 0 else 1.0 if ahead == 0 else 0.0


def earned(pair: Mapping[str, Any], later: bool = True) -> float:
    """What a finished pair made, for each dollar planned on both bets together.

    With `later` the second bet is placed at the price of the second look, for the amount that
    evens both endings out again. If it was gone by then, only the first bet stands. BET99 comes
    second, otherwise the under does: that order did best on past prices.
    """
    if pair["actual"] is None:
        return 0.0  # he did not play, so both bets are refunded
    over = pair["over_price"], pair["over_later"], pair["actual"] - pair["over_line"]
    under = pair["under_price"], pair["under_later"], pair["under_line"] - pair["actual"]
    first, second = (under, over) if pair["over_book"] == WITH_LISTS else (over, under)
    price, _, ahead = first
    planned, moved, other = second
    now: float | None = moved if later else planned
    stake = (1 / price) / (1 / price + 1 / planned)
    made: float = stake * (_back(price, ahead) - 1)
    if now:
        made += stake * price / now * (_back(now, other) - 1)
    return made


def taken(connection: Connection, books: set[str], day: str | None = None) -> list[dict[str, Any]]:
    """The pairs a person with these sportsbooks would have taken, each with its result.

    One for each player and stat: the first that came up, and of those seen together the best.
    """
    cursor = connection.execute(
        "SELECT * FROM pairs WHERE day = coalesce(?, day) ORDER BY found_at, profit DESC", [day]
    )
    names = [column[0] for column in cursor.description]
    found: dict[tuple[int, int, str], dict[str, Any]] = {}
    for values in cursor:
        row = dict(zip(names, values, strict=True))
        if {row["over_book"], row["under_book"]} <= books:
            found.setdefault((row["game_id"], row["player_id"], row["market"]), row)
    for row in found.values():
        settled = row["graded_at"] is not None
        counts = row["checked_at"] is not None
        row["earned"] = earned(row) if settled and counts else None
        row["at_once"] = earned(row, later=False) if settled and counts else None
        row["state"] = (
            "unknown" if settled and not counts
            else "waiting" if not settled
            else "void" if row["actual"] is None
            else "made" if row["earned"] >= -0.0005
            else "lost"
        )  # fmt: skip
    return list(found.values())


def pair_days(pairs: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What the pairs of each day came to, with one unit on both bets of each together."""
    days: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"picks": 0, "won": 0, "lost": 0, "waiting": 0, "profit": 0.0, "at_once": 0.0}
    )
    for pair in pairs:
        day = days[pair["day"]]
        day["picks"] += 1
        day["won"] += pair["state"] == "made"
        day["lost"] += pair["state"] == "lost"
        day["waiting"] += pair["state"] == "waiting"
        day["profit"] += pair["earned"] or 0
        day["at_once"] += pair["at_once"] or 0
    return [{"day": day, "current": True, **days[day]} for day in sorted(days)]


@dataclass(frozen=True)
class PairRecord:
    """Shares are per dollar on both bets together. The error is one standard error by game."""

    pairs: int
    settled: int
    made: int  # did not lose money
    average: float | None
    average_error: float | None
    at_once: float | None
    stood: float | None  # how often both bets together still paid at the second look


def _still_pays(pair: Mapping[str, Any]) -> bool:
    prices = pair["over_later"], pair["under_later"]
    return all(prices) and 1 / prices[0] + 1 / prices[1] < 1


def pair_record(pairs: Iterable[Mapping[str, Any]]) -> dict[str, PairRecord]:
    """All pairs first, then the groups that may differ. Empty groups are left out."""
    rows = list(pairs)
    parts = {
        "All pairs": rows,
        "With BET99": [r for r in rows if WITH_LISTS in (r["over_book"], r["under_book"])],
        "Without BET99": [r for r in rows if WITH_LISTS not in (r["over_book"], r["under_book"])],
        "Over from a “20+” list": [r for r in rows if not r["over_main"]],
        "Both on the usual line": [r for r in rows if r["over_main"]],
        "Found 1% to 2%": [r for r in rows if r["profit"] < 0.02],
        "Found 2% to 4%": [r for r in rows if 0.02 <= r["profit"] < 0.04],
        "Found 4% and more": [r for r in rows if r["profit"] >= 0.04],
    }
    return {name: _summary(part) for name, part in parts.items() if part}


def _summary(rows: list[Mapping[str, Any]]) -> PairRecord:
    done = [row for row in rows if row["state"] in ("made", "lost")]
    seen = [row for row in rows if row["checked_at"]]
    average = sum(row["earned"] for row in done) / len(done) if done else None
    error = None
    if average is not None:
        games: dict[int, float] = defaultdict(float)
        for row in done:
            games[row["game_id"]] += row["earned"] - average
        if len(games) >= FEWEST_GAMES:
            error = sqrt(sum(each**2 for each in games.values())) / len(done)
    return PairRecord(
        pairs=len(rows),
        settled=len(done),
        made=sum(row["state"] == "made" for row in done),
        average=average,
        average_error=error,
        at_once=sum(row["at_once"] for row in done) / len(done) if done else None,
        stood=sum(map(_still_pays, seen)) / len(seen) if seen else None,
    )
