"""The current prices, matched to the forecast's games and players."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from functools import cached_property, lru_cache
from statistics import mean, median
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import american_to_decimal, fair_chances
from nba_picks.rating.judge import Bet
from nba_picks.rating.score import MAX_AGE_MINUTES, MAX_PAYBACK, Offer
from nba_picks.stats.names import nickname, plain_name
from nba_picks.storage.database import Connection, stamp

OPPOSITE = {
    Side.HOME: Side.AWAY, Side.AWAY: Side.HOME, Side.OVER: Side.UNDER, Side.UNDER: Side.OVER,
}  # fmt: skip

# Read only to check other prices against. Nobody in Ontario can bet at them, and the feed has
# no player bets for Pinnacle.
REFERENCE = {"pinnacle", "novig", "prophetx", "polymarket_us", "kalshi"}
# At these people bet against each other. In the last hours before a game, the results sided with
# them, not with the sportsbooks, see docs/EXPERIMENTS.md. Polymarket showed no such thing.
EXCHANGES = {"novig", "prophetx", "kalshi"}
WITHOUT_SAY = {"polymarket_us"}
# What both sides of a bet cost together, for one that pays 1. Outside of this one side is a
# leftover and says nothing about the chance. That happens mostly at exchanges, where nobody has
# to offer a fair price: on past games their chances became worse from about 1.09 on.
BOTH_SIDES_COST = (0.97, 1.25)
AT_AN_EXCHANGE = 1.09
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
    since: datetime | None = None  # when this price was first seen


@dataclass(frozen=True)
class Board:
    offers: dict[Bet, dict[str, Offer]]  # by bet, then by sportsbook
    origins: dict[tuple[Bet, str], Origin]
    unmatched: set[str]  # names in the feed that the forecast does not know
    now: datetime

    @cached_property
    def lines(self) -> dict[tuple[int, Market, int | None], list[float]]:
        """Every line that somebody prices, for each stat of each player."""
        found: dict[tuple[int, Market, int | None], set[float]] = defaultdict(set)
        for bet in self.offers:
            if bet.player_id and bet.line is not None:
                found[bet.game_id, bet.market, bet.player_id].add(bet.line)
        return {key: sorted(lines) for key, lines in found.items()}

    @cached_property
    def starts(self) -> dict[int, datetime]:
        return {bet.game_id: origin.commence_time for (bet, _), origin in self.origins.items()}


def read_board(connection: Connection, forecast: Forecast, now: datetime) -> Board:
    """The prices of the day that we have a forecast for."""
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
    board = read_prices(connection, games, players, (now, _midnight(forecast.day, 1)), now)
    offers = board.offers
    gaps = {}
    for game in games.values():
        winner = offers.get(Bet(game, Market.MONEYLINE, Side.HOME, None), {})
        for chance in [offer.market_chance for offer in winner.values() if offer.market_chance]:
            gaps[game] = abs(chance - forecast.home_wins_by_more_than(game, 0))
    for bet, books in offers.items():
        if bet.player_id and bet.game_id in gaps:
            gap = gaps[bet.game_id]
            offers[bet] = {book: replace(offer, game_gap=gap) for book, offer in books.items()}
    return board


@dataclass(frozen=True)
class NextDay:
    """The games after those we have a forecast for. Only their prices are known."""

    day: date
    games: dict[int, dict[str, Any]]
    names: dict[int, str]  # of the players
    board: Board


def read_next(
    connection: Connection, day: date, schedule: pl.DataFrame, roster: pl.DataFrame, now: datetime
) -> NextDay:
    """Prices of a later day. A player counts for the team he last played for."""
    rows = {row["game_id"]: row for row in schedule.iter_rows(named=True)}
    games = {
        (nickname(row["home_name"]), nickname(row["away_name"])): game for game, row in rows.items()
    }
    teams = {row[side]: game for game, row in rows.items() for side in ("home_id", "away_id")}
    players, names = {}, {}
    for player, name, team in roster.select("player_id", "player_name", "team_id").iter_rows():
        if team in teams:
            players[teams[team], plain_name(name)] = player
            names[player] = name
    hours = max(now, _midnight(day)), _midnight(day, 1)
    return NextDay(day, rows, names, read_prices(connection, games, players, hours, now))


def _midnight(day: date, after: int = 0) -> datetime:
    return datetime.combine(day + timedelta(days=after), time(), ZoneInfo("America/New_York"))


def read_prices(
    connection: Connection,
    games: dict[tuple[str, str], int],
    players: dict[tuple[int, str], int],
    between: tuple[datetime, datetime],
    now: datetime,
) -> Board:
    """Every price of the games that start in this time, matched to our games and players.

    `games` goes by the short names of the home and the away team, `players` by game and plain name.
    """
    columns = (
        "home_team, away_team, book, market, side, player, line, american, "
        "min(last_polled, seen_at) AS seen, source, region, event_id, commence_time"
    )
    hours = [stamp(each) for each in between]
    rows = connection.execute(
        f"SELECT * FROM (SELECT {columns}, 1 AS main, first_polled FROM odds_quotes "
        "WHERE is_current AND NOT suspended AND commence_time > ? AND commence_time < ? "
        f"UNION ALL SELECT {columns}, 0, since FROM extra_lines "
        "WHERE commence_time > ? AND commence_time < ? AND last_polled > ?) "
        # The same bet can come twice. The main line, then the price stated to be Ontario's,
        # comes last and wins.
        "ORDER BY main, region = 'ON', seen",
        [*hours, *hours, stamp(now - EXTRAS_FOR)],
    ).fetchall()
    # Books spell some players differently, such as Alexandre and Alex Sarr. The feed gives both
    # the same number, so one book with our spelling is enough to know them all.
    numbers = {
        plain_name(player): number
        for player, number in connection.execute(
            "SELECT DISTINCT player, player_id FROM odds_quotes "
            "WHERE is_current AND player_id IS NOT NULL"
        )
    }
    by_number = {
        numbers[plain]: player for (_, plain), player in players.items() if plain in numbers
    }
    playing = {(game, player) for (game, _), player in players.items()}
    prices: dict[Bet, dict[str, tuple[float, datetime]]] = defaultdict(dict)
    origins = {}
    unmatched = set()
    for home, away, book, market, side, player, line, american, seen, *origin, main, since in rows:
        game = games.get((nickname(home), nickname(away)))
        if game is None:
            unmatched.add(f"{away} at {home}")
            continue
        player_id = players.get((game, plain_name(player))) if player else None
        if player and player_id is None:
            player_id = by_number.get(numbers.get(plain_name(player), ""))
            player_id = player_id if (game, player_id) in playing else None
        if player and player_id is None:
            unmatched.add(player)
            continue
        bet = Bet(game, Market(market), Side(side), line, player_id)
        prices[bet][book] = (american_to_decimal(american), datetime.fromisoformat(seen))
        source, region, event, start = origin
        origins[bet, book] = Origin(
            source,
            region,
            event,
            player,
            datetime.fromisoformat(start),
            bool(main),
            datetime.fromisoformat(since) if since else None,
        )
    offers = {bet: _offers(prices, bet, now) for bet in list(prices)}
    return Board(offers, origins, unmatched, now)


def other_side(bet: Bet) -> Bet:
    line = bet.line
    if bet.market is Market.SPREAD and line is not None:
        line = -line
    return Bet(bet.game_id, bet.market, OPPOSITE[bet.side], line, bet.player_id)


@lru_cache(maxsize=20_000)
def _fair(price: float, opposite: float) -> float:
    return fair_chances([price, opposite])[0]


def compare(offer: Offer, others: Iterable[Offer]) -> Offer:
    """Add what the other sportsbooks think, going only by prices seen at about the same time.

    An older price often looks generous just because the others have moved since.
    """
    now = offer.age_minutes or 0
    known = {
        other.book: other.fair
        for other in others
        if other.fair is not None and (other.age_minutes or 0) - now <= MAX_AGE_MINUTES
    }
    return replace(
        offer,
        others=len(known),
        others_chance=mean(known.values()) if known else None,
        judges=tuple(known),
    )


def _offers(
    prices: dict[Bet, dict[str, tuple[float, datetime]]], bet: Bet, now: datetime
) -> dict[str, Offer]:
    here, opposite = prices[bet], prices.get(other_side(bet), {})
    fair = {
        book: _fair(price, opposite[book][0])
        for book, (price, _) in here.items()
        if book in opposite
        and BOTH_SIDES_COST[0]
        < 1 / price + 1 / opposite[book][0]
        < (AT_AN_EXCHANGE if book in EXCHANGES | WITHOUT_SAY else BOTH_SIDES_COST[1])
    }
    # The middle one, so that one strange price does not move it.
    market = median(fair.values()) if fair else None
    offered = [price for price, _ in here.values()]
    # A mistake must not make every other price look poor.
    sound = [price for price in offered if market is None or price * market <= MAX_PAYBACK]
    best = max(sound or offered)
    offers = {
        book: Offer(
            book=book,
            price=price,
            age_minutes=(now - seen).total_seconds() / 60,
            fair=fair.get(book),
            best_price=best,
            market_chance=market,
        )
        for book, (price, seen) in here.items()
    }
    return {
        book: compare(offer, (other for name, other in offers.items() if name != book))
        for book, offer in offers.items()
    }
