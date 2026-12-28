"""The current prices, matched to the forecast's games and players."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from functools import lru_cache
from statistics import median
from zoneinfo import ZoneInfo

from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import american_to_decimal, fair_chances
from nba_picks.rating.judge import Bet
from nba_picks.rating.score import MAX_PAYBACK, TRUST, Offer
from nba_picks.stats.names import nickname, plain_name
from nba_picks.storage.database import Connection, stamp

OPPOSITE = {
    Side.HOME: Side.AWAY, Side.AWAY: Side.HOME, Side.OVER: Side.UNDER, Side.UNDER: Side.OVER,
}  # fmt: skip

# Read only to check other prices against. Nobody in Ontario can use the last two, and the
# feed has no player bets for Pinnacle.
REFERENCE = {"pinnacle", "novig", "prophetx"}
# An extra line that has not come back in this long is taken to be gone.
EXTRAS_FOR = timedelta(minutes=10)


@dataclass(frozen=True)
class Origin:
    """Where a price came from, to find the same bet again later."""

    source: str
    region: str
    event_id: str
    player: str
    commence_time: datetime
    main: bool = True  # the book's main line for this stat


@dataclass(frozen=True)
class Board:
    offers: dict[Bet, dict[str, Offer]]  # by bet, then by sportsbook
    origins: dict[tuple[Bet, str], Origin]
    unmatched: set[str]  # names in the feed that the forecast does not know


def read_board(
    connection: Connection,
    forecast: Forecast,
    now: datetime,
    trust: Mapping[Market | None, float] | None = None,
) -> Board:
    """`trust` holds the learned share for each stat, and under None the one for all stats."""
    trust = trust or {}
    usual = trust.get(None, TRUST)
    midnight = datetime.combine(forecast.day, time(), ZoneInfo("America/New_York"))
    columns = (
        "home_team, away_team, book, market, side, player, line, american, "
        "min(last_polled, seen_at) AS seen, source, region, event_id, commence_time"
    )
    hours = [stamp(now), stamp(midnight + timedelta(days=1))]
    rows = connection.execute(
        f"SELECT * FROM (SELECT {columns}, 1 AS main FROM odds_quotes "
        "WHERE is_current AND NOT suspended AND commence_time > ? AND commence_time < ? "
        f"UNION ALL SELECT {columns}, 0 FROM extra_lines "
        "WHERE commence_time > ? AND commence_time < ? AND last_polled > ?) "
        # The same bet can come twice. The main line, then the price stated to be Ontario's,
        # comes last and wins.
        "ORDER BY main, region = 'ON', seen",
        [*hours, *hours, stamp(now - EXTRAS_FOR)],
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
    for home, away, book, market, side, player, line, american, seen, *origin, main in rows:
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
        origins[bet, book] = Origin(
            source, region, event, player, datetime.fromisoformat(start), bool(main)
        )
    offers = {bet: _offers(prices, bet, now, trust.get(bet.market, usual)) for bet in list(prices)}
    gaps = {}
    for game in games.values():
        winner = offers.get(Bet(game, Market.MONEYLINE, Side.HOME, None), {})
        for chance in [offer.market_chance for offer in winner.values() if offer.market_chance]:
            gaps[game] = abs(chance - forecast.home_wins_by_more_than(game, 0))
    for bet, books in offers.items():
        if bet.player_id and bet.game_id in gaps:
            gap = gaps[bet.game_id]
            offers[bet] = {book: replace(offer, game_gap=gap) for book, offer in books.items()}
    return Board(offers, origins, unmatched)


def other_side(bet: Bet) -> Bet:
    line = bet.line
    if bet.market is Market.SPREAD and line is not None:
        line = -line
    return Bet(bet.game_id, bet.market, OPPOSITE[bet.side], line, bet.player_id)


@lru_cache(maxsize=20_000)
def _fair(price: float, opposite: float) -> float:
    return fair_chances([price, opposite])[0]


def _offers(
    prices: dict[Bet, dict[str, tuple[float, datetime]]], bet: Bet, now: datetime, trust: float
) -> dict[str, Offer]:
    here, opposite = prices[bet], prices.get(other_side(bet), {})
    fair = [
        _fair(price, opposite[book][0]) for book, (price, _) in here.items() if book in opposite
    ]
    # The middle one, so that one strange price does not move it.
    market = median(fair) if fair else None
    offered = [price for price, _ in here.values()]
    # A mistake must not make every other price look poor.
    sound = [price for price in offered if market is None or price * market <= MAX_PAYBACK]
    best = max(sound or offered)
    return {
        book: Offer(
            book=book,
            price=price,
            age_minutes=(now - seen).total_seconds() / 60,
            books=len(here),
            best_price=best,
            market_chance=market,
            trust=trust,
        )
        for book, (price, seen) in here.items()
    }
