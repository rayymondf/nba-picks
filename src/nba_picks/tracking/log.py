"""Write picks down before tip-off."""

import json
from collections.abc import Iterable
from datetime import datetime

from nba_picks.odds.models import Market
from nba_picks.rating.before import was_a_pick
from nba_picks.rating.board import Board
from nba_picks.rating.picks import Pick
from nba_picks.storage.database import Connection, stamp, transaction

# Raise this whenever the model or the rules change, so records are never mixed.
VERSION = "model 9, rules 10"
# Bets that one rule held back are kept under a version of their own, away from the record.
HELD_BACK_BY = f"{VERSION}, held back by: "
# What the old way to pick would have chosen, to see on the same nights which way is better.
OLD_WAY = f"{VERSION}, the old way"

# One pick for each stat of a player at a sportsbook: book, game, market and player.
type Place = tuple[str, int, Market, int | None]


def place(pick: Pick) -> Place:
    return pick.offer.book, pick.bet.game_id, pick.bet.market, pick.bet.player_id


def found(connection: Connection, day: str) -> dict[Place, datetime]:
    """When each pick of the day passed every rule for the first time."""
    rows = connection.execute(
        "SELECT book, game_id, market, player_id, made_at FROM picks "
        "WHERE version = ? AND day = ? AND recommended",
        (VERSION, day),
    )
    return {
        (book, game, Market(market), player): datetime.fromisoformat(made)
        for book, game, market, player, made in rows
    }


def log_picks(
    connection: Connection, day: str, board: Board, picks: Iterable[Pick], now: datetime
) -> int:
    """Save picks that pass every rule, and bets held back only for being unproven.

    Bets that a single rule held back, and those the old way would pick, are saved apart. They
    are not counted here.

    The first time a bet qualifies at a book is the one that counts. Later changes are
    ignored, as they would be for someone who had already placed it.
    """
    saved = 0
    with transaction(connection):
        for pick in picks:
            versions = [VERSION] if pick.rating.tracked else []
            if rule := pick.rating.held_back_by:
                versions.append(HELD_BACK_BY + rule)
            # Only in the hours in which we pick too, so that both ways see the same prices.
            if not pick.offer.early and was_a_pick(pick.bet.market, pick.judgment, pick.offer):
                versions.append(OLD_WAY)
            if not versions:
                continue
            bet, offer, judgment, rating = pick.bet, pick.offer, pick.judgment, pick.rating
            origin = board.origins[bet, offer.book]
            row = {
                "made_at": stamp(now),
                "day": day,
                "commence_time": stamp(origin.commence_time),
                "book": offer.book,
                "label": pick.label,
                "game_id": bet.game_id,
                "market": bet.market.value,
                "side": bet.side.value,
                "line": bet.line,
                "player_id": bet.player_id,
                "price": offer.price,
                "chance": rating.chance,
                "push": judgment.push,
                "cautious": judgment.cautious,
                "expected": judgment.expected,
                "market_chance": offer.market_chance,
                "score": rating.score,
                "grade": rating.grade,
                "value": rating.value if rating.realistic is None else rating.realistic,
                "factors": json.dumps({f.name: round(f.effect, 4) for f in judgment.factors}),
                "source": origin.source,
                "region": origin.region,
                "event_id": origin.event_id,
                "feed_player": origin.player,
            }
            for version in versions:
                counted = version == VERSION
                each = row | {"version": version, "recommended": counted and rating.recommended}
                new = connection.execute(
                    f"INSERT INTO picks ({', '.join(each)}) VALUES ({', '.join('?' * len(each))}) "
                    "ON CONFLICT DO NOTHING",
                    list(each.values()),
                ).rowcount
                saved += new if counted else 0
    return saved
