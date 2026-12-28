"""Keeps the current ratings in memory and refreshes them when prices or news change."""

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl

from nba_picks import daily
from nba_picks.config import Settings
from nba_picks.model import recipe as recipes
from nba_picks.model.recipe import Recipe
from nba_picks.model.tonight import Forecast, News
from nba_picks.rating.board import Board, read_board
from nba_picks.rating.picks import Pick, rate_board
from nba_picks.service.scoreboard import Scoreboard
from nba_picks.stats import early, tables
from nba_picks.stats.hoopr import current_season
from nba_picks.storage import database
from nba_picks.tracking.forecasts import log_forecasts
from nba_picks.tracking.log import Place, found, log_picks
from nba_picks.workers import pool as worker_pool

log = logging.getLogger(__name__)


def _in_own_process(settings: Settings, day: date, news: News) -> Forecast:
    """Forecasting needs five seasons of stats, up to 2 GB in training.

    A process of its own gives all of that back when it ends, so the app stays small.
    """
    with worker_pool(1) as pool:
        return pool.submit(daily.make_forecast, settings, day, news).result()


@dataclass(frozen=True)
class Snapshot:
    """One consistent set of ratings. Never changed, only replaced."""

    made_at: datetime
    forecast: Forecast
    board: Board
    rated: dict[str, list[Pick]]
    found: dict[Place, datetime] = field(default_factory=dict)  # when each became a pick


class Live:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.snapshot: Snapshot | None = None
        self.problem: str | None = "getting ready"
        self.scores = Scoreboard(settings.data_dir)
        self._lock = threading.Lock()
        self._basis: tuple[date, News, tuple[float, tuple[date, ...]], Recipe] | None = None
        self._forecast: Forecast | None = None

    def refresh(self) -> None:
        """Rate the current prices. A failure keeps the last ratings and says why."""
        with self._lock:
            try:
                self.snapshot = self._rate(datetime.now(UTC))
                self.problem = None
            except (ValueError, FileNotFoundError) as error:
                self.problem = str(error)
                log.warning("no new ratings: %s", error)
            except Exception:
                # Whatever went wrong, the screens must not pass off old ratings as new.
                self.problem = "something went wrong while rating; see data/app.log"
                log.exception("no new ratings")

    def _rate(self, now: datetime) -> Snapshot:
        season = current_season(daily.today())
        path = tables.table_path(self.settings.data_dir, "schedule", season)
        day = daily.next_slate(tables.load(self.settings.data_dir, "schedule", [season]), now)
        if day is None:
            raise ValueError("no NBA games in the next three days")
        forecast = self._current_forecast(day, path)
        self.scores.remember(forecast, now)
        with database.opened(self.settings.database) as connection:
            board = read_board(connection, forecast, now)
            rated = rate_board(forecast, board)
            every = [pick for picks in rated.values() for pick in picks]
            saved = log_picks(connection, day.isoformat(), board, every, now)
            log_forecasts(connection, day.isoformat(), board, every, now)
            since = found(connection, day.isoformat())
        log.info("rated %s bets, logged %s new picks", sum(map(len, rated.values())), saved)
        return Snapshot(now, forecast, board, rated, since)

    def _current_forecast(self, day: date, schedule: Path) -> Forecast:
        """The forecast takes seconds, so it is redone only for new stats, news or recipe."""
        news = daily.read_news(self.settings, day)
        nights = tuple(early.nights(self.settings.data_dir, pl.read_parquet(schedule)))
        stats = (schedule.stat().st_mtime, nights)
        basis = (day, news, stats, recipes.load(self.settings.data_dir))
        if self._forecast is None or basis != self._basis:
            started = time.monotonic()
            self._forecast = _in_own_process(self.settings, day, news)
            self._basis = basis
            log.info(
                "new forecast in %.0f seconds, from games through %s",
                time.monotonic() - started, self._forecast.models.trained_through,
            )  # fmt: skip
            if self._forecast.days_behind:
                log.warning("last night's games are not in the stats yet")
        return self._forecast
