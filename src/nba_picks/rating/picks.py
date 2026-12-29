"""The daily top picks for each sportsbook, and ratings for bets a person makes up."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import combinations
from math import exp, log
from statistics import mean

from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import TEAM_TOTALS, YES_OR_NO, Market, Side
from nba_picks.rating.board import (
    EXCHANGES,
    REFERENCE,
    WITHOUT_SAY,
    Board,
    compare,
    other_side,
)
from nba_picks.rating.judge import STAT_OF, Bet, Judgment, judge, prepare, stat_name
from nba_picks.rating.score import (
    MAX_AGE_MINUTES,
    MAX_LEGS,
    PICK_WITHIN,
    Leg,
    Offer,
    Rating,
    rate,
    rate_parlay,
)

# How far another sportsbook's line may be from the bet and still say something about it.
LINES_APART = 2.0
# In the hours in which we pick, two or more betting exchanges together get this much of the say.
EXCHANGES_SAY = 0.80
# Not for combined stats, where the exchanges were no better than the sportsbooks.
ONE_STAT = {
    Market.POINTS, Market.REBOUNDS, Market.ASSISTS, Market.THREES, Market.STEALS, Market.BLOCKS,
    Market.TURNOVERS,
}  # fmt: skip


@dataclass(frozen=True)
class Pick:
    bet: Bet
    label: str
    judgment: Judgment
    offer: Offer
    rating: Rating
    at_home: bool | None = None

    @property
    def leg(self) -> Leg:
        return Leg(self.bet, self.judgment, self.offer, self.at_home)


@dataclass(frozen=True)
class Parlay:
    legs: list[Pick]
    rating: Rating


def label(forecast: Forecast, bet: Bet) -> str:
    game = forecast.matchups.get(bet.game_id)
    if game is None:
        raise ValueError("that game is not on this day's schedule")
    matchup = f"{game['away_name']} at {game['home_name']}"
    side = bet.side.value
    if bet.market in STAT_OF:
        found = forecast.people.get((bet.game_id, bet.player_id or 0))
        if found is None:
            raise ValueError("that player is out or not expected to play")
        name = found[1]["player_name"]
        if bet.market in YES_OR_NO:
            wish = "to get" if bet.side is Side.OVER else "not to get"
            return f"{name} {wish} a {stat_name(bet.market)}"
        return f"{name} {side} {bet.line:g} {stat_name(bet.market)}"
    if bet.market is Market.TOTAL:
        return f"{matchup}: {side} {bet.line:g} points"
    if bet.market in TEAM_TOTALS:
        scorer = game["home_name"] if bet.market is Market.HOME_TOTAL else game["away_name"]
        return f"{scorer} {side} {bet.line:g} points"
    team = game["home_name"] if bet.side is Side.HOME else game["away_name"]
    return f"{team} to win" if bet.market is Market.MONEYLINE else f"{team} {bet.line:+g}"


def at_home(forecast: Forecast, bet: Bet) -> bool | None:
    if bet.player_id is None:
        return None
    return bool(forecast.people[bet.game_id, bet.player_id][1]["is_home"])


def check_against_others(
    forecast: Forecast, board: Board, bet: Bet, offers: dict[str, Offer]
) -> dict[str, Offer]:
    """Add what the other sportsbooks think of a player's bet, also when their line differs.

    If they have 24.5 where this bet is 25.5, we see how far apart we are at 24.5 and take over
    that difference at 25.5. Only the nearest line of each sportsbook counts. Close to the game
    the betting exchanges together count for most of it.
    """
    start = board.starts.get(bet.game_id)
    early = start is not None and start - board.now > PICK_WITHIN
    if not bet.player_id or bet.line is None:
        return {book: replace(offer, early=early) for book, offer in offers.items()}
    near = _nearest(forecast, board, bet)
    ours = _log_odds(_without_ties(forecast, bet))
    by_exchanges = bet.market in ONE_STAT and not early
    checked = {}
    for book, offer in offers.items():
        latest = (offer.age_minutes or 0) + MAX_AGE_MINUTES
        known = {
            name: each.apart for name, each in near.items() if name != book and each.age <= latest
        }
        chance = 1 / (1 + exp(-ours - _together(known, by_exchanges))) if known else None
        checked[book] = replace(
            offer, others=len(known), others_chance=chance, judges=tuple(known), early=early
        )
    return checked


@dataclass(frozen=True)
class Opinion:
    """What another sportsbook thinks of a bet, from its price for the same or a nearby line."""

    book: str
    line: float | None  # none for the winner of a game
    price: float  # what it pays at that line
    chance: float  # of the bet itself, without the sportsbook's margin


def opinions(forecast: Forecast, board: Board, pick: Pick) -> list[Opinion]:
    """Everybody whose price counts in the chance of this pick, the highest chance first."""
    if not pick.bet.player_id or pick.bet.line is None:
        # On a game, only prices for exactly the same bet count.
        same = board.offers.get(pick.bet, {})
        found = [
            Opinion(name, pick.bet.line, same[name].price, same[name].fair or 0)
            for name in pick.offer.judges
            if name in same
        ]
        return sorted(found, key=lambda each: -each.chance)
    near = _nearest(forecast, board, pick.bet)
    ours = _log_odds(_without_ties(forecast, pick.bet))
    found = [
        Opinion(name, near[name].line, near[name].price, 1 / (1 + exp(-ours - near[name].apart)))
        for name in pick.offer.judges
        if name in near
    ]
    return sorted(found, key=lambda each: -each.chance)


@dataclass(frozen=True)
class Uncounted:
    """Another source with a price for exactly this bet that does not count in its chance."""

    book: str
    price: float
    why: str


def uncounted(board: Board, pick: Pick) -> list[Uncounted]:
    """Who else sells exactly this bet without counting in its chance, the best price first."""
    offers = board.offers.get(pick.bet, {})
    opposite = board.offers.get(other_side(pick.bet), {})
    found = []
    for name, offer in offers.items():
        if name == pick.offer.book or (name in pick.offer.judges and offer.fair is not None):
            continue
        if name in WITHOUT_SAY:
            why = "its prices were no better guide than the others in our tests"
        elif name not in opposite:
            why = "it prices only one side, so its cut is unknown"
        elif offer.fair is None:
            why = "its two sides cost too much together, so nobody really bets there"
        else:
            why = "its price is too old"
        found.append(Uncounted(name, offer.price, why))
    return sorted(found, key=lambda each: -each.price)


@dataclass(frozen=True)
class _Near:
    line: float
    price: float
    apart: float  # how far from our own chance, in log-odds
    age: float


def _nearest(forecast: Forecast, board: Board, bet: Bet) -> dict[str, _Near]:
    """For each sportsbook, its line closest to this bet that says something about it."""
    near: dict[str, _Near] = {}
    assert bet.line is not None
    for line in board.lines.get((bet.game_id, bet.market, bet.player_id), []):
        away = abs(line - bet.line)
        if away > LINES_APART:
            continue
        theirs = replace(bet, line=line)
        for book, other in board.offers.get(theirs, {}).items():
            if book in WITHOUT_SAY or other.fair is None:
                continue
            if book not in near or away < abs(near[book].line - bet.line):
                apart = _log_odds(other.fair) - _log_odds(_without_ties(forecast, theirs))
                near[book] = _Near(line, other.price, apart, other.age_minutes or 0)
    return near


def _together(known: dict[str, float], by_exchanges: bool) -> float:
    """The average of what the others think, or mostly that of the exchanges just before a game."""
    exchanges = [apart for name, apart in known.items() if name in EXCHANGES]
    books = [apart for name, apart in known.items() if name not in EXCHANGES]
    if by_exchanges and len(exchanges) >= 2:
        together = mean(exchanges)
        return together + (1 - EXCHANGES_SAY) * (mean(books) - together) if books else together
    return mean([*exchanges, *books])


def _without_ties(forecast: Forecast, bet: Bet) -> float:
    judgment = judge(forecast, bet)
    return judgment.chance / (1 - judgment.push)


def _log_odds(chance: float) -> float:
    chance = min(0.999, max(0.001, chance))
    return log(chance / (1 - chance))


def rate_board(forecast: Forecast, board: Board) -> dict[str, list[Pick]]:
    """Every bet at every sportsbook, best first. Each bet is judged once for all books."""
    prepare(forecast, board.offers)
    picks = defaultdict(list)
    for bet, every in board.offers.items():
        offers = {book: offer for book, offer in every.items() if book not in REFERENCE}
        if not offers:
            continue
        judgment, name = judge(forecast, bet), label(forecast, bet)
        for book, offer in check_against_others(forecast, board, bet, offers).items():
            rating = rate(bet.market, judgment, offer)
            picks[book].append(Pick(bet, name, judgment, offer, rating))
    return {
        book: sorted(found, key=lambda pick: -pick.rating.score)
        for book, found in sorted(picks.items())
    }


def top_picks(rated: Iterable[Pick], count: int = 10) -> list[Pick]:
    """The best recommended picks, at most one for each player or game line."""
    chosen, used = [], set()
    for pick in rated:
        subject = pick.bet.player_id or (pick.bet.game_id, "game")
        if pick.rating.recommended and subject not in used:
            chosen.append(pick)
            used.add(subject)
    return chosen[:count]


def top_parlays(picks: list[Pick], count: int = 3) -> list[Parlay]:
    """The best recommended parlays built from one sportsbook's top picks."""
    found = []
    for size in range(2, MAX_LEGS + 1):
        for legs in combinations(picks, size):
            if len({pick.bet.game_id for pick in legs}) == size:
                rating = rate_parlay([pick.leg for pick in legs])
                if rating.recommended:
                    found.append(Parlay(list(legs), rating))
    return sorted(found, key=lambda parlay: -parlay.rating.score)[:count]


def rate_own(
    forecast: Forecast, board: Board, bet: Bet, book: str, price: float | None = None
) -> Pick:
    """Rate a bet somebody made up. A typed `price` is used instead of the feed's."""
    offers = board.offers.get(bet, {})
    listed = offers.get(book)
    if price is None and listed is None:
        raise ValueError(f"{book} has no current price for this bet, so type in the one you see")
    if price is None and listed is not None:
        offer = listed
    else:
        others = [offer for name, offer in offers.items() if name != book]
        offer = compare(Offer(book, price or 0.0), others)
        if others:
            offer = replace(
                offer,
                best_price=max([offer.price, *(other.price for other in others)]),
                market_chance=others[0].market_chance,
                game_gap=others[0].game_gap,
            )
    judgment = judge(forecast, bet)
    offer = check_against_others(forecast, board, bet, {book: offer})[book]
    rating = rate(bet.market, judgment, offer)
    return Pick(bet, label(forecast, bet), judgment, offer, rating, at_home(forecast, bet))
