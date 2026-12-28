"""Both sides of one player's number, at two sportsbooks that disagree.

The over at one and the under at the other can together cost less than one of them pays. Then the
result does not matter, and neither does our forecast. How it did on past prices is in
docs/EXPERIMENTS.md, "Both sides at two sportsbooks".
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from statistics import median

from nba_picks.odds.models import PLAYER_MARKETS, YES_OR_NO, Market, Side
from nba_picks.rating.board import REFERENCE, Board
from nba_picks.rating.judge import Bet
from nba_picks.rating.score import Offer

# An older price has often moved already. Some sportsbooks reach the feed every 8 minutes or so.
MAX_AGE_MINUTES = 10.0
# Pairs that cost a little are kept too, to show how close the nearest one is.
LEAST = -0.03
# A profit boost mostly asks for a price of at least this. The apps differ, so the page says so.
BOOST_FROM = 1.5
# In the test, about half of the best pairs had a price this far above the other sportsbooks.
FAR_ABOVE = 1.1


@dataclass(frozen=True)
class Half:
    bet: Bet
    offer: Offer
    since: datetime  # when this price was first seen


@dataclass(frozen=True)
class Pair:
    over: Half
    under: Half

    @property
    def profit(self) -> float:
        """Per dollar over both bets, when the stakes are split so that each pays back the same."""
        return 1 / (1 / self.over.offer.price + 1 / self.under.offer.price) - 1


def boosted(price: float, boost: float) -> float:
    """A profit boost adds to what is won, not to the stake that comes back."""
    return 1 + (price - 1) * (1 + boost)


def is_far_above(board: Board, half: Half) -> bool:
    """Whether the sportsbook pays far more than the others, so its price may be old or wrong."""
    offers = board.offers[half.bet]
    others = [
        each.price
        for book, each in offers.items()
        if book != half.offer.book and book not in REFERENCE
    ]
    return len(others) > 1 and offers[half.offer.book].price > FAR_ABOVE * median(others)


def find_pairs(board: Board, now: datetime, boost: float = 0.0, at: str = "") -> list[Pair]:
    """Best first. The over's line is never above the under's, so both can never lose.

    Only each sportsbook's main line, because only those were tested. The board can be an hour old
    at night, so the age of a price and the start of a game are checked again at `now`.

    With a profit `boost` at one sportsbook, one side of each pair is there, at the boosted price.
    """
    waited = (now - board.now).total_seconds() / 60
    sides: dict[tuple[int, Market, int | None], dict[Side, list[Half]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for bet, offers in board.offers.items():
        if bet.market not in PLAYER_MARKETS or bet.market in YES_OR_NO or bet.line is None:
            continue
        for book, offer in offers.items():
            origin = board.origins[bet, book]
            if (
                book not in REFERENCE
                and origin.main
                and origin.since is not None
                and (offer.age_minutes or 0) + waited <= MAX_AGE_MINUTES
                and origin.commence_time > now
            ):
                if boost and book == at:
                    if offer.price < BOOST_FROM:
                        continue
                    offer = replace(offer, price=boosted(offer.price, boost))
                half = Half(bet, offer, origin.since)
                sides[bet.game_id, bet.market, bet.player_id][bet.side].append(half)
    pairs = [
        Pair(over, under)
        for found in sides.values()
        for over in found[Side.OVER]
        for under in found[Side.UNDER]
        if over.offer.book != under.offer.book
        and (over.bet.line or 0) <= (under.bet.line or 0)
        and (not boost or at in (over.offer.book, under.offer.book))
    ]
    return sorted(
        (pair for pair in pairs if pair.profit >= LEAST), key=lambda pair: pair.profit, reverse=True
    )
