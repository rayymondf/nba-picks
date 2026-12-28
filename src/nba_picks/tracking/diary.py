"""The bets a person really placed: what each cost, how it ended, and what is left of the money.

This is separate from the picks. A pick is judged at the price we saw, a bet in here at the price
and the stake that were really used.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import polars as pl

from nba_picks.model.features import with_combos
from nba_picks.odds.models import Market, Side
from nba_picks.rating.both import are_two_sides
from nba_picks.rating.judge import Bet
from nba_picks.storage.database import Connection, stamp, transaction
from nba_picks.tracking.grade import RECHECK, settle

log = logging.getLogger(__name__)
# Stakes are in cents, so two sides never pay back exactly the same.
ENOUGH = 0.98


@dataclass(frozen=True)
class Placed:
    bet: Bet
    book: str
    label: str
    price: float
    stake: float
    day: str
    commence_time: datetime
    event_id: str | None


def add(connection: Connection, placed: list[Placed], now: datetime) -> None:
    """Write down bets that were placed together, all of them or none."""
    with transaction(connection):
        for each in placed:
            connection.execute(
                "INSERT INTO placed_bets (placed_at, day, commence_time, book, label, game_id, "
                "market, side, line, player_id, price, stake, event_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    stamp(now), each.day, stamp(each.commence_time), each.book, each.label,
                    each.bet.game_id, each.bet.market.value, each.bet.side.value, each.bet.line,
                    each.bet.player_id, each.price, each.stake, each.event_id,
                ],
            )  # fmt: skip


def remove(connection: Connection, number: int) -> bool:
    """Take out a bet that was written down by mistake."""
    with transaction(connection):
        gone = connection.execute("DELETE FROM placed_bets WHERE id = ?", [number]).rowcount
    return bool(gone)


def _rows(connection: Connection, where: str = "TRUE", values: tuple[Any, ...] = ()) -> Any:
    cursor = connection.execute(
        f"SELECT * FROM placed_bets WHERE {where} ORDER BY commence_time DESC, id DESC", values
    )
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def settle_placed(
    connection: Connection, box: pl.DataFrame, now: datetime, early: bool = False
) -> int:
    """Settle every placed bet whose game is in the box scores, by the same rules as the picks."""
    waiting = _rows(
        connection,
        "result IS NULL OR (NOT ? AND commence_time > ?)",
        (early, stamp(now - RECHECK)),
    )
    box = with_combos(box.filter(pl.col("game_id").is_in({each["game_id"] for each in waiting})))
    settled = 0
    with transaction(connection):
        for each in waiting:
            rows = box.filter(pl.col("game_id") == each["game_id"])
            if rows.is_empty():
                continue
            actual, result = settle(each, rows)
            # The first box score may not name everyone, so a missing player waits.
            if early and result == "void":
                continue
            settled += each["result"] is None
            connection.execute(
                "UPDATE placed_bets SET actual = ?, result = ? WHERE id = ?",
                [actual, result, each["id"]],
            )
    return settled


def settle_safely(
    connection: Connection, box: pl.DataFrame, now: datetime, early: bool = False
) -> None:
    """The same, but a fault in here must never stop the stats, prices or picks."""
    try:
        settle_placed(connection, box, now, early)
    except Exception:
        log.exception("could not settle the placed bets")


def profit(placed: dict[str, Any]) -> float | None:
    if placed["result"] is None:
        return None
    if placed["result"] == "won":
        return float(placed["stake"] * (placed["price"] - 1))
    return -float(placed["stake"]) if placed["result"] == "lost" else 0.0


def bet_of(placed: dict[str, Any]) -> Bet:
    return Bet(
        placed["game_id"], Market(placed["market"]), Side(placed["side"]), placed["line"],
        placed["player_id"],
    )  # fmt: skip


def diary(connection: Connection) -> list[dict[str, Any]]:
    """Every placed bet, the latest game first, with its profit once the game is over.

    `covered` is the part of what it pays back that bets on the other side pay back too, and
    `held` is what that part of the other side cost. Two bets on one side share the other side.
    """
    rows = _rows(connection)
    bets = [bet_of(each) for each in rows]
    pays = [each["stake"] * each["price"] for each in rows]
    shown = []
    for number, (each, bet) in enumerate(zip(rows, bets, strict=True)):
        against = [at for at, other in enumerate(bets) if are_two_sides(bet, other)]
        other = sum(pays[at] for at in against)
        # Everyone on this side that the same bets would cover.
        beside = sum(
            pays[at] for at in range(len(rows))
            if at == number or (against and are_two_sides(bets[at], bets[against[0]]))
        )  # fmt: skip
        part = min(1.0, other / beside)
        cost = sum(rows[at]["stake"] for at in against)
        shown.append(
            {
                **each,
                "profit": profit(each),
                "covered": 1.0 if part >= ENOUGH else part,
                "held": cost * pays[number] / beside,
            }
        )
    return shown
