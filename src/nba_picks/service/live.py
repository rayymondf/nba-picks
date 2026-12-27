"""Keeps the current ratings in memory and refreshes them when prices or news change."""

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from nba_picks import daily
from nba_picks.config import Settings
from nba_picks.model.tonight import Forecast, News
from nba_picks.rating.board import Board, read_board
from nba_picks.rating.picks import Pick, rate_board
from nba_picks.stats import tables
from nba_picks.stats.hoopr import current_season
from nba_picks.storage import database
from nba_picks.tracking.log import log_picks

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    """One consistent set of ratings. Never changed, only replaced."""

    made_at: datetime
    forecast: Forecast
    board: Board
    rated: dict[str, list[Pick]]


class Live:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.snapshot: Snapshot | None = None
        self.problem: str | None = "getting ready"
        self._lock = threading.Lock()
        self._basis: tuple[date, News, float] | None = None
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

    def _rate(self, now: datetime) -> Snapshot:
        season = current_season(daily.today())
        path = tables.table_path(self.settings.data_dir, "schedule", season)
        day = daily.next_slate(tables.load(self.settings.data_dir, "schedule", [season]), now)
        if day is None:
            raise ValueError("no NBA games in the next three days")
        forecast = self._current_forecast(day, path)
        with database.opened(self.settings.database) as connection:
            board = read_board(connection, forecast, now)
            rated = rate_board(forecast, board)
            every = (pick for picks in rated.values() for pick in picks)
            saved = log_picks(connection, day.isoformat(), board, every, now)
        log.info("rated %s bets, logged %s new picks", sum(map(len, rated.values())), saved)
        return Snapshot(now, forecast, board, rated)

    def _current_forecast(self, day: date, schedule: Path) -> Forecast:
        """The forecast takes seconds, so it is redone only for new stats or new news."""
        news = daily.read_news(self.settings, day)
        basis = (day, news, schedule.stat().st_mtime)
        if self._forecast is None or basis != self._basis:
            self._forecast = daily.make_forecast(self.settings, day, news)
            self._basis = basis
        return self._forecast
