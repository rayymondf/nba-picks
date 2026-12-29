"""The daily cycle: new stats, a retrained model, and a forecast for today's games."""

import logging
import sqlite3
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import httpx
import polars as pl

from nba_picks.config import Settings
from nba_picks.model.tonight import Forecast, News, forecast
from nba_picks.stats import early, hoopr, quality, tables
from nba_picks.stats.hoopr import current_season
from nba_picks.stats.matchups import CODES
from nba_picks.stats.names import nickname, plain_name
from nba_picks.stats.refresh import refresh_stats
from nba_picks.storage import archive, database
from nba_picks.tracking.diary import settle_safely
from nba_picks.tracking.forecasts import grade_forecasts
from nba_picks.tracking.grade import grade
from nba_picks.tracking.pairs import grade_pairs

log = logging.getLogger(__name__)


def today() -> date:
    """The NBA's date, which changes at midnight Eastern time."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def next_slate(schedule: pl.DataFrame, now: datetime) -> date | None:
    """The first day with a game still to start, among the next few days."""
    local = now.astimezone(ZoneInfo("America/New_York"))
    hour = local.hour + local.minute / 60
    ahead = schedule.filter(
        (pl.col("game_date") > local.date())
        | ((pl.col("game_date") == local.date()) & (pl.col("tip_hour") > hour))
    )
    day: date | None = ahead["game_date"].min()  # type: ignore[assignment]
    return day if day and (day - local.date()).days <= 3 else None


def read_news(settings: Settings, day: date) -> News:
    try:
        with database.opened(settings.database) as connection:
            latest = database.load_news(connection, day, datetime.now(UTC))
    except sqlite3.Error as error:
        log.warning("no injury news, the database gave %s", type(error).__name__)
        return News()
    return News(
        known=latest.fresh,
        out=frozenset(map(plain_name, latest.out)),
        uncertain=frozenset(map(plain_name, latest.uncertain)),
        doubted=frozenset(map(plain_name, latest.doubted)),
        starters=frozenset(map(plain_name, latest.starters)),
        confirmed=frozenset(map(plain_name, latest.confirmed)),
        teams={
            plain_name(name): nickname(CODES.get(team, team)) for name, team in latest.teams.items()
        },
    )


def make_forecast(settings: Settings, day: date, news: News | None = None) -> Forecast:
    """Refuses to predict from old stats, so a missed update cannot pass unnoticed."""
    seasons = list(range(settings.first_season, current_season(day) + 1))
    schedule = tables.load(settings.data_dir, "schedule", seasons[-1:])
    box = tables.load(settings.data_dir, "player_games", seasons[-1:])
    behind = quality.stale_days(early.add(settings.data_dir, box, schedule)[1], day)
    if behind > 1:
        raise ValueError(f"stats are {behind} days behind, run `nba-picks stats` first")
    if behind == 1:
        log.warning("last night's games are not in the stats yet")
    return forecast(settings.data_dir, seasons, day, news or read_news(settings, day), behind)


def days_behind(settings: Settings) -> int:
    """How many days of finished games the full stats are still missing."""
    day = today()
    path = tables.table_path(settings.data_dir, "schedule", current_season(day))
    if not path.exists():
        return 1
    schedule = tables.load(settings.data_dir, "schedule", [current_season(day)])
    return quality.stale_days(schedule, day)


def news_published(settings: Settings) -> bool:
    """Whether the box scores changed at the source. If it cannot say, try again later."""
    try:
        with hoopr.client() as client:
            return hoopr.has_news(client, settings.data_dir, current_season(today()))
    except httpx.HTTPError as error:
        log.warning("could not ask for new box scores: %s", type(error).__name__)
        return False


def refresh_and_grade(settings: Settings) -> None:
    """Fetch new box scores, then settle the picks they decide."""
    refresh_stats(settings)
    box = tables.load(settings.data_dir, "player_games", [current_season(today())])
    with database.opened(settings.database) as connection:
        now = datetime.now(UTC)
        picks, forecasts = grade(connection, box, now), grade_forecasts(connection, box, now)
        pairs = grade_pairs(connection, box, now)
        log.info("graded %s picks, %s forecasts and %s pairs", picks, forecasts, pairs)
        archive.save_past_days(connection, settings.data_dir / "prices", now)
        database.thin_out(connection, now)
        settle_safely(connection, box, now)
