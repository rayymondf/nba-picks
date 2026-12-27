"""The current prices, matched to the forecast's games and players."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from nba_picks.model.tonight import Forecast, plain_name
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import american_to_decimal, fair_chances
from nba_picks.rating.judge import Bet
from nba_picks.rating.score import Offer
from nba_picks.storage.database import Connection, stamp

OPPOSITE = {
    Side.HOME: Side.AWAY, Side.AWAY: Side.HOME, Side.OVER: Side.UNDER, Side.UNDER: Side.OVER,
}  # fmt: skip


@dataclass(frozen=True)
class Origin:
    """Where a price came from, to find the same bet again later."""

    source: str
    region: str
    event_id: str
    player: str
    commence_time: datetime


@dataclass(frozen=True)
class Board:
    offers: dict[Bet, dict[str, Offer]]  # by bet, then by sportsbook
    origins: dict[tuple[Bet, str], Origin]
    unmatched: set[str]  # names in the feed that the forecast does not know


def nickname(team: str) -> str:
    """The last word: feeds disagree on "LA Clippers" and "Los Angeles Clippers"."""
    return team.split()[-1].lower()


def read_board(connection: Connection, forecast: Forecast, now: datetime) -> Board:
    midnight = datetime.combine(forecast.day, time(), ZoneInfo("America/New_York"))
    rows = connection.execute(
        "SELECT home_team, away_team, book, market, side, player, line, american, "
        "min(last_polled, seen_at), source, region, event_id, commence_time FROM odds_quotes "
        "WHERE is_current AND NOT suspended AND commence_time > ? AND commence_time < ? "
        # If two feeds have the same book, the price stated to be Ontario's comes last and wins.
        "ORDER BY region = 'ON', seen_at",
        [stamp(now), stamp(midnight + timedelta(days=1))],
    ).fetchall()
    games = {
        (nickname(home), nickname(away)): game
        for game, home, away in forecast.schedule.select(
            "game_id", "home_name", "away_name"
        ).iter_rows()
    }
    players = {
        (game, plain): player
        for game, plain, player in forecast.players.select(
            "game_id", "plain", "player_id"
        ).iter_rows()
    }
    prices: dict[Bet, dict[str, tuple[float, datetime]]] = defaultdict(dict)
    origins = {}
    unmatched = set()
    for home, away, book, market, side, player, line, american, seen, *origin in rows:
        game = games.get((nickname(home), nickname(away)))
        if game is None:
            unmatched.add(f"{away} at {home}")
            continue
        player_id = players.get((game, plain_name(player))) if player else None
        if player and player_id is None:
            unmatched.add(player)
            continue
        bet = Bet(game, Market(market), Side(side), line, player_id)
        prices[bet][book] = (american_to_decimal(american), datetime.fromisoformat(seen))
        source, region, event, start = origin
        origins[bet, book] = Origin(source, region, event, player, datetime.fromisoformat(start))
    return Board({bet: _offers(prices, bet, now) for bet in list(prices)}, origins, unmatched)


def other_side(bet: Bet) -> Bet:
    line = bet.line
    if bet.market is Market.SPREAD and line is not None:
        line = -line
    return Bet(bet.game_id, bet.market, OPPOSITE[bet.side], line, bet.player_id)


def _offers(
    prices: dict[Bet, dict[str, tuple[float, datetime]]], bet: Bet, now: datetime
) -> dict[str, Offer]:
    here, opposite = prices[bet], prices.get(other_side(bet), {})
    fair = [
        fair_chances([price, opposite[book][0]])[0]
        for book, (price, _) in here.items()
        if book in opposite
    ]
    best = max(price for price, _ in here.values())
    return {
        book: Offer(
            book=book,
            price=price,
            age_minutes=(now - seen).total_seconds() / 60,
            books=len(here),
            best_price=best,
            market_chance=sum(fair) / len(fair) if fair else None,
        )
        for book, (price, seen) in here.items()
    }
