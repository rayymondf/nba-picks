"""The web service behind the app's screens."""

import logging
import mimetypes
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager, contextmanager
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from ipaddress import ip_address
from math import prod
from pathlib import Path
from sqlite3 import Connection
from threading import Lock
from typing import Annotated, Any

import polars as pl
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi import Path as InPath
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from nba_picks import VERSION
from nba_picks.model.features import DOUBLES, SMALL_STATS, STATS
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import decimal_to_american, read_price
from nba_picks.rating.board import Board, other_side
from nba_picks.rating.both import (
    Half,
    Pair,
    find_other_side,
    find_pairs,
    is_far_above,
    turn_bonus_into_cash,
)
from nba_picks.rating.judge import Bet, judge
from nba_picks.rating.picks import (
    Opinion,
    Pick,
    Uncounted,
    at_home,
    label,
    opinions,
    rate_own,
    top_parlays,
    top_picks,
    uncounted,
)
from nba_picks.rating.score import Leg, Rating, rate_parlay
from nba_picks.rating.together import chance_together
from nba_picks.service import explore
from nba_picks.service.live import Live, Snapshot
from nba_picks.service.phone import Phone
from nba_picks.service.scoreboard import starts_at
from nba_picks.storage import database
from nba_picks.tracking import diary
from nba_picks.tracking.forecasts import morning
from nba_picks.tracking.log import place
from nba_picks.tracking.pairs import pair_days, pair_record, taken
from nba_picks.tracking.record import every_day, every_pick, report, rules_on_trial
from nba_picks.tracking.trust import learn

# Windows can report .js files as plain text, which browsers refuse to run.
mimetypes.add_type("text/javascript", ".js")

# bet365 has no free feed, so its prices are typed in.
TYPED_ONLY = {"bet365": "bet365"}
BOOKS = {
    "fanduel": "FanDuel",
    "draftkings": "DraftKings",
    "betmgm": "BetMGM",
    "thescorebet": "theScore Bet",
    "betrivers": "BetRivers",
    "bet99": "BET99",
    "hardrock": "Hard Rock Bet",
    "ballybet": "Bally Bet",
    "tonybet": "TonyBet",
}
log = logging.getLogger(__name__)
NAMES = {**BOOKS, **TYPED_ONLY}
# Sources that only judge other prices.
JUDGES = {
    "pinnacle": "Pinnacle", "novig": "Novig", "prophetx": "ProphetX", "kalshi": "Kalshi",
    "polymarket_us": "Polymarket",
}  # fmt: skip
WEB = Path(__file__).parent / "web"
MOST_FOR_A_BONUS = 60  # of the ways to turn a bonus bet into cash
# Prices known to be Ontario's. The feed says so for FanDuel and theScore Bet. DraftKings was
# compared with an Ontario account on 2026-12-27, BET99 with its Ontario site on 2026-12-28.
# Others may differ from the app in Ontario.
ONTARIO = {"fanduel", "thescorebet", "draftkings", "bet99"}


class BetRequest(BaseModel):
    game_id: int
    market: Market
    side: Side
    line: float | None = Field(None, ge=-100, le=400)
    player_id: int | None = None


Price = Annotated[str, Field(max_length=10, description="Such as 1.91 or -110")]


class TypedPrices(BaseModel):
    """Prices read off a sportsbook's app. Anything left out comes from the feed."""

    legs: list[Price | None] = Field(default_factory=list, max_length=6)
    parlay: Price | None = None


class RateRequest(BaseModel):
    legs: list[BetRequest] = Field(min_length=1, max_length=6)
    books: dict[str, TypedPrices] = Field(min_length=1, max_length=len(NAMES))


class PlacedBet(BetRequest):
    book: str
    price: Price
    stake: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    label: str | None = Field(None, max_length=120)


class PlacedRequest(BaseModel):
    """Bets that were placed together, such as both sides of one line."""

    bets: list[PlacedBet] = Field(min_length=1, max_length=2)


class ScreenProblem(BaseModel):
    text: str = Field(max_length=500)


class ParlayRequest(BaseModel):
    bets: list[BetRequest] = Field(max_length=60)


# The screens use nothing from other sites, so the browser is told to refuse all of it.
HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def _own_address(host: str | None) -> bool:
    """Only an address like 127.0.0.1. Another site could point its own name at this app."""
    if host == "localhost":
        return True
    try:
        return host is not None and bool(ip_address(host))
    except ValueError:
        return False


def _asked_here(x_app: Annotated[str | None, Header()] = None) -> None:
    """Browsers let any site send a plain request here, but not one with this header."""
    if x_app is None:
        raise HTTPException(403, "only the app's own buttons can do this")


# The slider on Today starts here. Worse prices are only counted.
LOWEST_RETURN = -0.10


def _short(value: Any) -> Any:
    """Five decimals are plenty for a screen, and make the reply a third smaller."""
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, dict):
        return {key: _short(each) for key, each in value.items()}
    return [_short(each) for each in value] if isinstance(value, list) else value


def _rating(rating: Rating) -> dict[str, Any]:
    return {**asdict(rating), "recommended": rating.recommended}


def show(pick: Pick, now: datetime, made_at: datetime) -> dict[str, Any]:
    offer, judgment = pick.offer, pick.judgment
    age = offer.age_minutes
    return {
        **asdict(pick.bet),
        "label": pick.label,
        "book": offer.book,
        "price": round(offer.price, 3),
        "american": decimal_to_american(offer.price),
        "price_age_minutes": None if age is None else age + (now - made_at).total_seconds() / 60,
        "others": offer.others,
        "judges": [(NAMES | JUDGES).get(book, book) for book in offer.judges],
        "best_price": offer.best_price,
        "others_chance": offer.others_chance,
        "chance": pick.rating.chance,
        "own_chance": judgment.chance,
        "push": judgment.push,
        "expected": judgment.expected,
        "start": judgment.start,
        "factors": [asdict(factor) for factor in judgment.factors],
        "rating": _rating(pick.rating),
    }


def _last_look(board: Board) -> datetime | None:
    """When the newest price on the board was seen."""
    ages = [each.age_minutes for books in board.offers.values() for each in books.values()]
    known = [age for age in ages if age is not None]
    return board.now - timedelta(minutes=min(known)) if known else None


def newest(snapshot: Snapshot, count: int = 10) -> list[dict[str, Any]]:
    """Picks that can be bet on now, the latest found first, up to `count` a sportsbook."""
    here = {place(pick): pick for picks in snapshot.rated.values() for pick in reversed(picks)
            if pick.rating.recommended and place(pick) in snapshot.found}  # fmt: skip
    ordered = sorted(
        here, key=lambda each: (snapshot.found[each], here[each].rating.score), reverse=True
    )
    # Many are found at the same moment. One sportsbook must not push out the picks of another.
    shown: Counter[str] = Counter()
    latest = []
    for each in ordered:
        shown[here[each].offer.book] += 1
        if shown[here[each].offer.book] <= count:
            latest.append(each)
    return [
        {
            "book": here[each].offer.book,
            "label": here[each].label,
            "price": round(here[each].offer.price, 3),
            "found_at": snapshot.found[each],
        }
        for each in latest
    ]


def create_app(
    live: Live,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
    phone: Phone | None = None,
    jobs: explore.Jobs | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def nothing(app: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(title="NBA picks", lifespan=lifespan or nothing, docs_url=None, redoc_url=None)

    def current() -> Snapshot:
        if live.snapshot is None:
            raise HTTPException(503, live.problem or "getting ready")
        return live.snapshot

    one_at_a_time = Lock()

    @contextmanager
    def history() -> Iterator[Connection]:
        """For the four requests of Results. At the same time they take four times as long."""
        with one_at_a_time, database.opened(live.settings.database) as connection:
            yield connection

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        snapshot = live.snapshot
        books = [
            {
                "key": key,
                "name": name,
                "bets": len(snapshot.rated.get(key, [])) if snapshot else 0,
                "typed_only": key in TYPED_ONLY,
                "ontario_price": key in ONTARIO,
            }
            for key, name in NAMES.items()
        ]
        return {
            "version": VERSION,
            "who_guarded_whom": live.settings.matchups,
            "books": books,
            "problem": live.problem,
            "updated_at": snapshot and snapshot.made_at,
            "scores_at": live.scores.updated_at,
            "games_on": sum(card.status == "live" for card in live.scores.cards),
            "day": snapshot and snapshot.forecast.day,
            "injury_report": bool(snapshot and snapshot.forecast.news.known),
            "stats_days_behind": snapshot and snapshot.forecast.days_behind,
            "unmatched": sorted(snapshot.board.unmatched) if snapshot else [],
            "newest": newest(snapshot) if snapshot else [],
        }

    @app.get("/api/board/{book}")
    def board(book: str, every: bool = False) -> dict[str, Any]:
        """The best-scored bet for each player and stat, and each game line, best first.

        With `every`, all lines, except those far too expensive to be of use.
        """
        snapshot, now = current(), datetime.now(UTC)
        if book not in NAMES:
            raise HTTPException(404, "unknown sportsbook")
        rated = snapshot.rated.get(book, [])
        best: dict[tuple[int, Market, int | None], Pick] = {}
        # Bets that pass every rule come first, whatever a rejected one scores.
        for pick in sorted(rated, key=lambda each: not each.rating.recommended):
            best.setdefault((pick.bet.game_id, pick.bet.market, pick.bet.player_id), pick)
        shown = list(best.values())
        if every:
            shown = [each for each in rated if (each.rating.realistic or -1) >= LOWEST_RETURN]
        lately = explore.recent(live.settings.data_dir, snapshot.forecast)
        return {
            "updated_at": snapshot.made_at,
            "day": snapshot.forecast.day,
            "rated": len(rated),
            "bets": _short(
                [
                    {
                        **show(pick, now, snapshot.made_at),
                        # Only the ordinary lists of a betting app have both an over and an under.
                        "both_sides": book in snapshot.board.offers.get(other_side(pick.bet), {}),
                        "recent": lately.get(pick.bet.player_id, {}).get(pick.bet.market),
                        "found_at": snapshot.found.get(place(pick))
                        if pick.rating.recommended
                        else None,
                    }
                    for pick in shown
                ]
            ),
        }

    @app.get("/api/opinions/{book}")
    def think(
        book: str,
        game: int,
        market: Market,
        side: Side,
        price: Annotated[float, Query(gt=1)],
        player: int | None = None,
        line: float | None = None,
    ) -> dict[str, list[dict[str, Any]]]:
        """What every other sportsbook thinks of one bet, for the chart that explains it."""
        snapshot, bet = current(), Bet(game, market, side, line, player)
        listed = snapshot.board.offers.get(bet, {}).get(book)
        typed = None if listed and abs(listed.price - price) < 0.001 else price
        try:
            pick = rate_own(snapshot.forecast, snapshot.board, bet, book, typed)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None

        def named(each: Opinion | Uncounted) -> dict[str, Any]:
            return {**_short(asdict(each)), "name": (NAMES | JUDGES).get(each.book, each.book)}

        return {
            "counted": [named(each) for each in opinions(snapshot.forecast, snapshot.board, pick)],
            "uncounted": [named(each) for each in uncounted(snapshot.board, pick)],
        }

    @app.get("/api/both")
    def both(
        boost: Annotated[float, Query(ge=0, le=1)] = 0,
        at: str = "",
        player: int | None = None,
        bonus: bool = False,
        books: str = "",
    ) -> dict[str, Any]:
        """The over at one sportsbook and the under at another, the pairs that pay most first.

        With a profit boost, such as 0.3 at "fanduel", one of the two sides is that boosted bet.
        With `bonus`, one side is a bonus bet at `at`, and those that leave most cash come first.
        With `player`, only the pairs on that player, and with `books` only at these sportsbooks.
        """
        snapshot, now = current(), datetime.now(UTC)
        forecast, later = snapshot.forecast, snapshot.later
        people = {key: row["player_name"] for (_, key), (_, row) in forecast.people.items()}
        days = [(forecast.day, forecast.matchups, people, snapshot.board)]
        if later:
            days.append((later.day, later.games, later.names, later.board))

        wanted = set(books.split(",")) if books else NAMES.keys()

        def found(whole: Board) -> list[Pair]:
            offers = {
                bet: {book: offer for book, offer in offers.items() if book in wanted}
                for bet, offers in whole.offers.items()
                if player is None or bet.player_id == player
            }
            board = replace(whole, offers=offers)
            if bonus:
                return turn_bonus_into_cash(board, now, at)[:MOST_FOR_A_BONUS]
            return find_pairs(board, now, boost, at)

        def half(board: Board, each: Half) -> dict[str, Any]:
            book = each.offer.book
            waited = (now - board.now).total_seconds() / 60
            return {
                "book": book,
                "side": each.bet.side,
                "line": each.bet.line,
                "price": round(each.offer.price, 5),
                "price_age_minutes": (each.offer.age_minutes or 0) + waited,
                "price_without_boost": round(board.offers[each.bet][book].price, 5),
                "far_above": is_far_above(board, each),
                "since": each.since,
                "ontario_price": book in ONTARIO,
                "main": board.origins[each.bet, book].main,
            }

        def pairs() -> Iterator[dict[str, Any]]:
            for day, games, names, board in days:
                for pair in found(board):
                    bet = pair.over.bet
                    game = games[bet.game_id]
                    yield {
                        "day": day,
                        "game_id": bet.game_id,
                        **{key: game[key] for key in ("home_name", "away_name", "tip_hour")},
                        "market": bet.market,
                        "player_id": bet.player_id,
                        "player_name": names[bet.player_id] if bet.player_id else None,
                        "profit": round(pair.profit, 5),
                        "kept": round(pair.kept(at), 5) if bonus else None,
                        "over": half(board, pair.over),
                        "under": half(board, pair.under),
                    }

        return {
            "day": forecast.day,
            "days": [
                {
                    "day": day,
                    "games": len(games),
                    "priced": len({bet.game_id for bet in board.offers if bet.player_id}),
                }
                for day, games, _, board in days
            ],
            "prices_at": _last_look(snapshot.board),
            "pairs": sorted(pairs(), key=lambda pair: -(pair["kept"] if bonus else pair["profit"])),
        }

    @app.post("/api/parlays/{book}")
    def parlays(book: str, request: ParlayRequest) -> list[dict[str, Any]]:
        """The best parlays that use only the given bets. The first ten that can be used count."""
        snapshot, now = current(), datetime.now(UTC)
        rated = {pick.bet: pick for pick in snapshot.rated.get(book, [])}
        bets = [Bet(leg.game_id, leg.market, leg.side, leg.line, leg.player_id)
                for leg in request.bets]  # fmt: skip
        return [
            {
                "legs": [show(leg, now, snapshot.made_at) for leg in parlay.legs],
                "rating": _rating(parlay.rating),
            }
            for parlay in top_parlays(top_picks(rated[bet] for bet in bets if bet in rated))
        ]

    @app.get("/api/player/{game_id}/{player_id}")
    def player(game_id: int, player_id: int) -> dict[str, Any]:
        """Recent games, and our chance at every line, for the chart and the line slider."""
        try:
            return explore.player(
                live.settings.data_dir, current().forecast, current().board, game_id, player_id
            )
        except ValueError as error:
            raise HTTPException(404, str(error)) from None

    @app.get("/api/results")
    def results() -> dict[str, Any]:
        """Every forecast compared with what happened."""
        with history() as connection:
            learned = {
                market.value if market else "all": asdict(each)
                for market, each in learn(connection).items()
            }
            return asdict(morning(connection)) | {"trust": learned}

    @app.get("/api/model")
    def model() -> dict[str, Any]:
        """How fresh everything is, what runs next, and how the nightly training went."""
        with database.opened(live.settings.database) as connection:
            fresh = explore.freshness(live.settings.data_dir, connection)
        return {**fresh, "jobs": jobs.upcoming() if jobs else [],
                "training": explore.training(live.settings.data_dir),
                "running": jobs.running() if jobs else False,
                "scores_at": live.scores.updated_at}  # fmt: skip

    @app.post("/api/run/{job}", dependencies=[Depends(_asked_here)])
    def run(job: str) -> dict[str, bool]:
        """Start an update or a training session now."""
        if jobs is None or not jobs.start(job):
            raise HTTPException(409, "that is already running or cannot run right now")
        return {"started": True}

    @app.post("/api/problem", dependencies=[Depends(_asked_here)])
    def problem(report: ScreenProblem) -> None:
        """A screen failed in the browser. Keep it in the log, on this computer only."""
        log.warning("screen problem: %s", " ".join(report.text.split()))

    @app.get("/api/games")
    def games() -> list[dict[str, Any]]:
        """The day's games and everyone expected to play, for building a bet."""
        forecast = current().forecast
        columns = ["player_id", "player_name", "team", "is_home", "position", "expected_minutes",
                   *[f"expected_{stat}" for stat in (*STATS, *SMALL_STATS, *DOUBLES)]]  # fmt: skip
        result = []
        for game in forecast.schedule.sort("tip_hour").iter_rows(named=True):
            players = forecast.players.filter(pl.col("game_id") == game["game_id"])
            shown = ("game_id", "home_name", "away_name", "tip_hour")
            result.append(
                {
                    **{name: game[name] for name in shown},
                    "starts_at": starts_at(forecast.day, game["tip_hour"]),
                    "home_wins": forecast.home_wins_by_more_than(game["game_id"], 0),
                    **explore.game(forecast, game["game_id"]),
                    "players": players.select(columns)
                    .sort("expected_minutes", descending=True)
                    .to_dicts(),
                }
            )
        return result

    @app.get("/api/scoreboard")
    def scoreboard() -> list[dict[str, Any]]:
        """Tonight's games and the coming ones, with the live score and what we expect now."""
        shown: list[dict[str, Any]] = _short(live.scores.view())
        return shown

    @app.post("/api/rate")
    def rate_mine(request: RateRequest) -> dict[str, Any]:
        """Judge the user's own bet or parlay once, then rate it at each chosen sportsbook."""
        snapshot, now = current(), datetime.now(UTC)
        bets = [
            Bet(leg.game_id, leg.market, leg.side, leg.line, leg.player_id) for leg in request.legs
        ]
        if unknown := set(request.books) - set(NAMES):
            raise HTTPException(404, f"unknown sportsbook: {', '.join(sorted(unknown))}")
        judged = []
        for number, bet in enumerate(bets, start=1):
            try:
                judgment = judge(snapshot.forecast, bet)
                name = label(snapshot.forecast, bet)
            except ValueError as error:
                raise HTTPException(422, f"bet {number}: {error}") from None
            judged.append({**asdict(bet), "label": name, **asdict(judgment)})

        homes = {
            bet.player_id: bool(at_home(snapshot.forecast, bet)) for bet in bets if bet.player_id
        }
        try:
            together = chance_together(bets, [single["chance"] for single in judged], homes)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

        def at(book: str, typed: TypedPrices) -> dict[str, Any]:
            prices = [*typed.legs, *[None] * len(bets)]
            total = read_price(typed.parlay) if typed.parlay else None
            shown: list[dict[str, Any] | None] = []
            legs: list[Leg] = []
            for bet, text, single in zip(bets, prices, judged, strict=False):
                price = read_price(text) if text else None
                known = price or book in snapshot.board.offers.get(bet, {})
                if not known and total:
                    # With a price for the whole parlay, a leg's own price is not needed.
                    price = 1 / max(single["chance"], 0.01)
                elif not known:
                    shown.append(None)
                    continue
                pick = rate_own(snapshot.forecast, snapshot.board, bet, book, price)
                two = book in snapshot.board.offers.get(other_side(bet), {})
                shown.append(
                    show(pick, now, snapshot.made_at) | {"both_sides": two} if known else None
                )
                legs.append(pick.leg)
            parlay, problem = None, None
            if len(bets) > 1 and len(legs) == len(bets):
                try:
                    rating = rate_parlay(legs, total)
                    price = total or prod(leg.offer.price for leg in legs)
                    parlay = {**_rating(rating), "price": price}
                except ValueError as error:
                    problem = str(error)
            return {"legs": shown, "parlay": parlay, "problem": problem}

        books = {}
        for book, typed in request.books.items():
            try:
                books[book] = at(book, typed)
            except ValueError as error:
                books[book] = {"legs": [], "parlay": None, "problem": str(error)}
        return {
            "judged": judged,
            "chance": together,
            "same_game": len({bet.game_id for bet in bets}) < len(bets),
            "books": books,
        }

    @app.get("/api/record")
    def record() -> dict[str, Any]:
        with history() as connection:
            return {
                name: {**asdict(entry), "enough": entry.enough, "verdict": entry.verdict}
                for name, entry in report(connection).items()
            }

    @app.get("/api/rules")
    def rules() -> dict[str, Any]:
        """How the bets did that a single rule held back."""
        with history() as connection:
            return {name: asdict(entry) for name, entry in rules_on_trial(connection).items()}

    @app.get("/api/days")
    def days() -> list[dict[str, Any]]:
        """What the picks of each day came to."""
        with history() as connection:
            return every_day(connection)

    @app.get("/api/day")
    def picks_of(day: date) -> list[dict[str, Any]]:
        """Every pick of one day, each with its result."""
        with history() as connection:
            return every_pick(connection, day.isoformat())

    @app.get("/api/pairs")
    def pairs(books: str) -> dict[str, Any]:
        """What both sides came to at these sportsbooks, day by day and in all."""
        with history() as connection:
            found = taken(connection, set(books.split(",")))
        record = {name: asdict(entry) for name, entry in pair_record(found).items()}
        return {"days": pair_days(found), "record": record}

    @app.get("/api/pairs/day")
    def pairs_of(day: date, books: str) -> list[dict[str, Any]]:
        """Every pair of one day, each with its result."""
        with history() as connection:
            return taken(connection, set(books.split(",")), day.isoformat())

    @app.get("/api/diary")
    def placed_bets() -> dict[str, Any]:
        """The bets that were really placed, and how the open ones could be covered now."""
        snapshot, now = live.snapshot, datetime.now(UTC)
        with history() as connection:
            bets = diary.diary(connection)
        for each in bets:
            each["covers"] = []
            if snapshot is None or each["result"] or each["covered"] == 1:
                continue
            pays = each["stake"] * each["price"]
            for half in find_other_side(snapshot.board, now, diary.bet_of(each), each["book"]):
                stake = pays * (1 - each["covered"]) / half.offer.price
                locked = pays - each["stake"] - each["held"] - stake
                if locked > 0:
                    each["covers"].append(
                        {
                            "book": half.offer.book,
                            "side": half.bet.side,
                            "line": half.bet.line,
                            "price": round(half.offer.price, 5),
                            "stake": round(stake, 2),
                            "profit": round(locked, 2),
                            "far_above": is_far_above(snapshot.board, half),
                            "ontario_price": half.offer.book in ONTARIO,
                        }
                    )
        done = [each for each in bets if each["profit"] is not None]
        return {
            "bets": bets,
            "settled": len(done),
            "staked": sum(each["stake"] for each in done),
            "profit": sum(each["profit"] for each in done),
        }

    @app.post("/api/diary", dependencies=[Depends(_asked_here)])
    def write_down(request: PlacedRequest) -> dict[str, int]:
        """Keep bets that a person placed. This places nothing anywhere."""
        snapshot = current()
        forecast, placed = snapshot.forecast, []
        for each in request.bets:
            if each.book not in NAMES:
                raise HTTPException(404, f"unknown sportsbook: {each.book[:30]}")
            if (each.line is None) != (each.market is Market.MONEYLINE):
                raise HTTPException(422, "that bet has no line")
            bet = Bet(each.game_id, each.market, each.side, each.line, each.player_id)
            game = forecast.matchups.get(bet.game_id)
            if game is None:
                raise HTTPException(422, "that game is not on the day the app shows now")
            try:
                price = read_price(each.price)
                # Someone can be ruled out after the bet was placed. Then his name comes along.
                known = each.player_id is None or (bet.game_id, bet.player_id) in forecast.people
                name = label(forecast, bet) if known or not each.label else each.label
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            start = starts_at(forecast.day, game["tip_hour"])
            event = next(
                (origin.event_id for (other, _), origin in snapshot.board.origins.items()
                 if other.game_id == bet.game_id), None,
            )  # fmt: skip
            placed.append(
                diary.Placed(
                    bet, each.book, name, price, each.stake, forecast.day.isoformat(), start, event
                )
            )
        with history() as connection:
            diary.add(connection, placed, datetime.now(UTC))
        return {"saved": len(placed)}

    @app.post("/api/diary/{number}/remove", dependencies=[Depends(_asked_here)])
    def take_out(number: Annotated[int, InPath(ge=1, lt=2**53)]) -> dict[str, bool]:
        with history() as connection:
            if not diary.remove(connection, number):
                raise HTTPException(404, "that bet is not in your list any more")
        return {"removed": True}

    @app.get("/api/phone")
    def invite() -> dict[str, str] | None:
        return phone.invite() if phone else None

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not _own_address(request.url.hostname):
            return PlainTextResponse("Open the app at http://127.0.0.1 instead.", 403)
        response = await call_next(request)
        response.headers.update(HEADERS)
        return response

    app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)
    if phone:
        app.middleware("http")(phone.guard)  # added last, so it runs first

    # Last, so that it does not hide the requests above.
    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
