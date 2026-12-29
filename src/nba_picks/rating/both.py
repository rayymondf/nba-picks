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
from nba_picks.rating.board import REFERENCE, Board, other_side
from nba_picks.rating.judge import Bet
from nba_picks.rating.score import PICK_WITHIN, Offer

# An older price has often moved already. Some sportsbooks reach the feed every 8 minutes or so.
MAX_AGE_MINUTES = 10.0
# More than 6 hours before a game prices move less: of the pairs that stood then, 91% to 95% still
# paid 15 minutes later. In the last hour that was 69%.
MAX_AGE_EARLY = 15.0
# With this sportsbook on one side, an over from a list such as "20 or more" paid too. Between the
# others such pairs only broke even, see docs/EXPERIMENTS.md.
WITH_LISTS = "bet99"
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

    def kept(self, at: str) -> float:
        """The cash left of a bonus bet at one of the two, per dollar of the bonus.

        A bonus bet pays only what it wins, not its stake. The other bet is with real money, just
        large enough that both endings leave the same.
        """
        first, second = self.over.offer, self.under.offer
        free, paid = (first, second) if first.book == at else (second, first)
        return (free.price - 1) * (paid.price - 1) / paid.price


def are_two_sides(one: Bet, other: Bet) -> bool:
    """Whether at least one of them wins, or gives its money back, whatever the player does."""
    if one.line is None or other.line is None or {one.side, other.side} != {Side.OVER, Side.UNDER}:
        return False
    over, under = (one, other) if one.side is Side.OVER else (other, one)
    return (
        (one.game_id, one.market, one.player_id) == (other.game_id, other.market, other.player_id)
        and over.line is not None and under.line is not None and over.line <= under.line
    )  # fmt: skip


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


def _from_a_list(board: Board, bet: Bet, book: str) -> bool:
    """Whether this is an over that a sportsbook sells without an under, such as "20 or more"."""
    alone = book not in board.offers.get(other_side(bet), {})
    return bet.side is Side.OVER and not board.origins[bet, book].main and alone


def _fresh(board: Board, now: datetime, bet: Bet, book: str, lists: bool = False) -> Half | None:
    """This bet at this sportsbook, if its price can be used for one side of a pair.

    Only each sportsbook's main line, and with `lists` also its overs of "20 or more". Other extra
    lines were not tested. The board can be some minutes old, so the age of a price and the start of
    a game are checked again at `now`.
    """
    offer, origin = board.offers[bet][book], board.origins[bet, book]
    age = (offer.age_minutes or 0) + (now - board.now).total_seconds() / 60
    early = origin.commence_time - now > PICK_WITHIN
    if (
        book in REFERENCE
        or not (origin.main or (lists and _from_a_list(board, bet, book)))
        or origin.since is None
        or age > (MAX_AGE_EARLY if early else MAX_AGE_MINUTES)
        or origin.commence_time <= now
    ):
        return None
    return Half(bet, offer, origin.since)


def find_other_side(board: Board, now: datetime, placed: Bet, book: str) -> list[Half]:
    """Every bet at another sportsbook that wins when a placed bet loses, the best price first."""
    found = [
        half
        for bet, offers in board.offers.items()
        if bet.market in PLAYER_MARKETS
        and bet.market not in YES_OR_NO
        and are_two_sides(placed, bet)
        for other in offers
        if other != book and (half := _fresh(board, now, bet, other)) is not None
    ]
    return sorted(found, key=lambda half: half.offer.price, reverse=True)


def find_pairs(board: Board, now: datetime, boost: float = 0.0, at: str = "") -> list[Pair]:
    """Best first. The over's line is never above the under's, so both can never lose.

    With a profit `boost` at one sportsbook, one side of each pair is there, at the boosted price.
    """
    sides: dict[tuple[int, Market, int | None], dict[Side, list[Half]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for bet, offers in board.offers.items():
        if bet.market not in PLAYER_MARKETS or bet.market in YES_OR_NO or bet.line is None:
            continue
        for book, offer in offers.items():
            half = _fresh(board, now, bet, book, lists=not boost)
            if half is None:
                continue
            if boost and book == at:
                if offer.price < BOOST_FROM:
                    continue
                half = replace(half, offer=replace(offer, price=boosted(offer.price, boost)))
            sides[bet.game_id, bet.market, bet.player_id][bet.side].append(half)
    pairs = [
        Pair(over, under)
        for found in sides.values()
        for over in found[Side.OVER]
        for under in found[Side.UNDER]
        if over.offer.book != under.offer.book
        and (over.bet.line or 0) <= (under.bet.line or 0)
        and (not boost or at in (over.offer.book, under.offer.book))
        and (
            board.origins[over.bet, over.offer.book].main
            or WITH_LISTS in (over.offer.book, under.offer.book)
        )
    ]
    return sorted(
        (pair for pair in pairs if pair.profit >= LEAST), key=lambda pair: pair.profit, reverse=True
    )


def turn_bonus_into_cash(board: Board, now: datetime, at: str) -> list[Pair]:
    """Where a bonus bet at `at` leaves the most cash, with the other side at another sportsbook.

    High prices do best, so winners of games and every "20 or more" count as well. Of each player
    and stat, and of each game, only the best way. A winner's home team stands as the over.
    """
    first = {Side.OVER, Side.HOME}
    sides: dict[tuple[int, Market, int | None], tuple[list[Half], list[Half]]] = defaultdict(
        lambda: ([], [])
    )
    for bet, offers in board.offers.items():
        lined = bet.market in PLAYER_MARKETS and bet.market not in YES_OR_NO
        if not lined and bet.market is not Market.MONEYLINE:
            continue
        for book in offers:
            if half := _fresh(board, now, bet, book, lists=True):
                key = bet.game_id, bet.market, bet.player_id
                sides[key][bet.side not in first].append(half)
    best = []
    for overs, unders in sides.values():
        pairs = [
            Pair(over, under)
            for over in overs
            for under in unders
            if over.offer.book != under.offer.book
            and at in (over.offer.book, under.offer.book)
            and (over.bet.line or 0) <= (under.bet.line or 0)
        ]
        if pairs:
            best.append(max(pairs, key=lambda pair: pair.kept(at)))
    return sorted(best, key=lambda pair: pair.kept(at), reverse=True)
