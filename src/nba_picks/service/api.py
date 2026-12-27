"""The web service behind the app's screens. It listens on this computer only."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

import polars as pl
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import decimal_to_american, read_price
from nba_picks.rating.judge import Bet
from nba_picks.rating.picks import Pick, rate_own, top_parlays, top_picks
from nba_picks.rating.score import Rating, rate_parlay
from nba_picks.service.live import Live, Snapshot
from nba_picks.storage import database
from nba_picks.tracking.record import report

# bet365 has no free feed, so its prices are typed in.
TYPED_ONLY = {"bet365": "bet365"}
BOOKS = {
    "fanduel": "FanDuel",
    "draftkings": "DraftKings",
    "betmgm": "BetMGM",
    "thescorebet": "theScore Bet",
    "betrivers": "BetRivers",
}
# Where the feed says each price applies. Others may differ from the app in Ontario.
ONTARIO = {"fanduel", "thescorebet"}


class LegRequest(BaseModel):
    game_id: int
    market: Market
    side: Side
    line: float | None = Field(None, ge=-100, le=400)
    player_id: int | None = None
    price: str | None = Field(None, max_length=10, description="Such as 1.91 or -110")


class RateRequest(BaseModel):
    book: str = Field(max_length=30)
    legs: list[LegRequest] = Field(min_length=1, max_length=6)
    price: str | None = Field(None, max_length=10, description="The whole parlay's price")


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
    live: Live, lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None
) -> FastAPI:
    @asynccontextmanager
    async def nothing(app: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(title="NBA picks", lifespan=lifespan or nothing)

    def current() -> Snapshot:
        if live.snapshot is None:
            raise HTTPException(503, live.problem or "getting ready")
        return live.snapshot

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        # Until the screens exist, show the page that lists and tries each request.
        return RedirectResponse("/docs")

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
            for key, name in {**BOOKS, **TYPED_ONLY}.items()
        ]
        return {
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
        if book not in {**BOOKS, **TYPED_ONLY}:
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

    @app.post("/api/rate")
    def rate_mine(request: RateRequest) -> dict[str, Any]:
        """Rate a bet or parlay the user built, at one sportsbook."""
        snapshot, now = current(), datetime.now(UTC)
        try:
            rated = [
                rate_own(
                    snapshot.forecast,
                    snapshot.board,
                    Bet(leg.game_id, leg.market, leg.side, leg.line, leg.player_id),
                    request.book,
                    read_price(leg.price) if leg.price else None,
                )
                for leg in request.legs
            ]
            total = read_price(request.price) if request.price else None
            parlay = rate_parlay([pick.leg for pick in rated], total) if len(rated) > 1 else None
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        return {
            "legs": [show(pick, now, snapshot.made_at) for pick in rated],
            "parlay": parlay and _rating(parlay),
        }

    @app.get("/api/record")
    def record() -> dict[str, Any]:
        with database.opened(live.settings.database) as connection:
            return {
                name: {**asdict(entry), "verdict": entry.verdict}
                for name, entry in report(connection).items()
            }

    return app
