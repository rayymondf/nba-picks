"""Write picks down before tip-off."""

import json
from collections.abc import Iterable
from datetime import datetime

from nba_picks.rating.board import Board
from nba_picks.rating.picks import Pick
from nba_picks.storage.database import Connection, stamp, transaction

# Raise this whenever the model or the rules change, so records are never mixed.
VERSION = "model 9, rules 6"
# Bets that one rule held back are kept under a version of their own, away from the record.
HELD_BACK_BY = f"{VERSION}, held back by: "


def log_picks(
    connection: Connection, day: str, board: Board, picks: Iterable[Pick], now: datetime
) -> int:
    """Save picks that pass every rule, and game lines held back only for being unproven.

    Bets that a single rule held back are saved too, to test that rule, but are not counted here.

    The first time a bet qualifies at a book is the one that counts. Later changes are
    ignored, as they would be for someone who had already placed it.
    """
    saved = 0
    with transaction(connection):
        for pick in picks:
            rule = pick.rating.held_back_by
            if not (pick.rating.tracked or rule):
                continue
            bet, offer, judgment, rating = pick.bet, pick.offer, pick.judgment, pick.rating
            origin = board.origins[bet, offer.book]
            row = {
                "version": HELD_BACK_BY + rule if rule else VERSION,
                "made_at": stamp(now),
                "day": day,
                "commence_time": stamp(origin.commence_time),
                "recommended": rating.recommended,
                "book": offer.book,
                "label": pick.label,
                "game_id": bet.game_id,
                "market": bet.market.value,
                "side": bet.side.value,
                "line": bet.line,
                "player_id": bet.player_id,
                "price": offer.price,
                "chance": judgment.chance,
                "push": judgment.push,
                "cautious": judgment.cautious,
                "expected": judgment.expected,
                "market_chance": offer.market_chance,
                "score": rating.score,
                "grade": rating.grade,
                "value": rating.value,
                "factors": json.dumps({f.name: round(f.effect, 4) for f in judgment.factors}),
                "source": origin.source,
                "region": origin.region,
                "event_id": origin.event_id,
                "feed_player": origin.player,
            }
            new = connection.execute(
                f"INSERT INTO picks ({', '.join(row)}) VALUES ({', '.join('?' * len(row))}) "
                "ON CONFLICT DO NOTHING",
                list(row.values()),
            ).rowcount
            saved += 0 if rule else new
    return saved
