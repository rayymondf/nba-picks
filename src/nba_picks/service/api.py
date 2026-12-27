"""The web service behind the app's screens."""

import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from math import prod
from pathlib import Path
from typing import Annotated, Any

import polars as pl
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from nba_picks import VERSION
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import decimal_to_american, read_price
from nba_picks.rating.judge import Bet, judge
from nba_picks.rating.picks import Pick, at_home, label, rate_own, top_parlays, top_picks
from nba_picks.rating.score import Leg, Rating, rate_parlay
from nba_picks.rating.together import chance_together
from nba_picks.service.live import Live, Snapshot
from nba_picks.service.phone import Phone
from nba_picks.storage import database
from nba_picks.tracking.record import report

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
}
NAMES = {**BOOKS, **TYPED_ONLY}
WEB = Path(__file__).parent / "web"
# Where the feed says each price applies. Others may differ from the app in Ontario.
ONTARIO = {"fanduel", "thescorebet"}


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
    books: dict[str, TypedPrices] = Field(min_length=1, max_length=8)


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
        "books": offer.books,
        "best_price": offer.best_price,
        "market_chance": offer.market_chance,
        "chance": judgment.chance,
        "cautious": judgment.cautious,
        "push": judgment.push,
        "expected": judgment.expected,
        "factors": [asdict(factor) for factor in judgment.factors],
        "rating": _rating(pick.rating),
    }


def create_app(
    live: Live,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
    phone: Phone | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def nothing(app: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(title="NBA picks", lifespan=lifespan or nothing)

    def current() -> Snapshot:
        if live.snapshot is None:
            raise HTTPException(503, live.problem or "getting ready")
        return live.snapshot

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
            "books": books,
            "problem": live.problem,
            "updated_at": snapshot and snapshot.made_at,
            "day": snapshot and snapshot.forecast.day,
            "injury_report": bool(snapshot and snapshot.forecast.news.known),
            "stats_days_behind": snapshot and snapshot.forecast.days_behind,
            "unmatched": sorted(snapshot.board.unmatched) if snapshot else [],
        }

    @app.get("/api/picks/{book}")
    def picks(book: str, count: int = 10) -> dict[str, Any]:
        """Top picks and parlays. If nothing passes, `closest` holds the best of the rest."""
        snapshot, now = current(), datetime.now(UTC)
        if book not in NAMES:
            raise HTTPException(404, "unknown sportsbook")
        rated = snapshot.rated.get(book, [])
        best = top_picks(rated, max(1, min(count, 50)))
        others = [pick for pick in rated if pick not in best][:10]
        return {
            "updated_at": snapshot.made_at,
            "day": snapshot.forecast.day,
            "rated": len(rated),
            "picks": [show(pick, now, snapshot.made_at) for pick in best],
            "closest": [show(pick, now, snapshot.made_at) for pick in others],
            "parlays": [
                {
                    "legs": [show(leg, now, snapshot.made_at) for leg in parlay.legs],
                    "rating": _rating(parlay.rating),
                }
                for parlay in top_parlays(best)
            ],
        }

    @app.get("/api/games")
    def games() -> list[dict[str, Any]]:
        """The day's games and everyone expected to play, for building a bet."""
        forecast = current().forecast
        columns = ["player_id", "player_name", "team", "position", "expected_minutes",
                   "expected_pts", "expected_reb", "expected_ast", "expected_fg3m"]  # fmt: skip
        result = []
        for game in forecast.schedule.sort("tip_hour").iter_rows(named=True):
            players = forecast.players.filter(pl.col("game_id") == game["game_id"])
            shown = ("game_id", "home_name", "away_name", "tip_hour")
            result.append(
                {
                    **{name: game[name] for name in shown},
                    "home_wins": forecast.home_wins_by_more_than(game["game_id"], 0),
                    "players": players.select(columns)
                    .sort("expected_minutes", descending=True)
                    .to_dicts(),
                }
            )
        return result

    @app.get("/api/lines/{game_id}")
    def lines(game_id: int, player_id: int | None = None) -> list[dict[str, Any]]:
        """Every line on offer for a game or one player, with each sportsbook's price."""
        offers = current().board.offers
        found = [bet for bet in offers if (bet.game_id, bet.player_id) == (game_id, player_id)]
        return [
            {**asdict(bet), "prices": {book: offer.price for book, offer in offers[bet].items()}}
            for bet in sorted(found, key=lambda bet: (bet.market, bet.side, bet.line or 0))
        ]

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
                name = label(snapshot.forecast, bet)
                judgment = judge(snapshot.forecast, bet)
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
                shown.append(show(pick, now, snapshot.made_at) if known else None)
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
        with database.opened(live.settings.database) as connection:
            return {
                name: {**asdict(entry), "verdict": entry.verdict}
                for name, entry in report(connection).items()
            }

    @app.get("/api/phone")
    def invite() -> dict[str, str] | None:
        return phone.invite() if phone else None

    @app.middleware("http")
    async def always_fresh(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response

    if phone:
        app.middleware("http")(phone.guard)  # added last, so it runs first

    # Last, so that it does not hide the requests above.
    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
