"""The daily top picks for each sportsbook, and ratings for bets a person makes up."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import combinations

import polars as pl

from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import Market, Side
from nba_picks.rating.board import Board
from nba_picks.rating.judge import STAT_OF, Bet, Judgment, judge, stat_name
from nba_picks.rating.score import MAX_LEGS, Leg, Offer, Rating, rate, rate_parlay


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
    games = forecast.schedule.filter(pl.col("game_id") == bet.game_id)
    if games.is_empty():
        raise ValueError("that game is not on this day's schedule")
    game = games.row(0, named=True)
    matchup = f"{game['away_name']} at {game['home_name']}"
    side = bet.side.value
    if bet.market in STAT_OF:
        found = forecast.players.filter(
            pl.col("player_id") == bet.player_id, pl.col("game_id") == bet.game_id
        )
        if found.is_empty():
            raise ValueError("that player is out or not expected to play")
        name = found.item(0, "player_name")
        return f"{name} {side} {bet.line:g} {stat_name(bet.market)}"
    if bet.market is Market.TOTAL:
        return f"{matchup}: {side} {bet.line:g} points"
    team = game["home_name"] if bet.side is Side.HOME else game["away_name"]
    return f"{team} to win" if bet.market is Market.MONEYLINE else f"{team} {bet.line:+g}"


def at_home(forecast: Forecast, bet: Bet) -> bool | None:
    if bet.player_id is None:
        return None
    player = (pl.col("player_id") == bet.player_id) & (pl.col("game_id") == bet.game_id)
    return bool(forecast.players.filter(player).item(0, "is_home"))


def rate_board(forecast: Forecast, board: Board) -> dict[str, list[Pick]]:
    """Every bet at every sportsbook, best first. Each bet is judged once for all books."""
    picks = defaultdict(list)
    for bet, offers in board.offers.items():
        judgment, name = judge(forecast, bet), label(forecast, bet)
        for book, offer in offers.items():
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
        typed = Offer(book, price or 0.0, books=len(others) + 1)
        offer = (
            replace(
                typed,
                best_price=max([typed.price, *(other.price for other in others)]),
                market_chance=others[0].market_chance,
            )
            if others
            else typed
        )
    judgment = judge(forecast, bet)
    rating = rate(bet.market, judgment, offer)
    return Pick(bet, label(forecast, bet), judgment, offer, rating, at_home(forecast, bet))
