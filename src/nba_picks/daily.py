"""The daily cycle: new stats, a retrained model, and a forecast for today's games."""

import logging
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import psycopg

from nba_picks.config import Settings
from nba_picks.model.tonight import Forecast, News, forecast, plain_name
from nba_picks.stats import quality, tables
from nba_picks.stats.hoopr import current_season
from nba_picks.stats.refresh import refresh_stats
from nba_picks.storage import database

log = logging.getLogger(__name__)


def today() -> date:
    """The NBA's date, which changes at midnight Eastern time."""
    return datetime.now(ZoneInfo("America/New_York")).date()


def read_news(settings: Settings, day: date) -> News:
    try:
        with database.connect(settings.database_url.get_secret_value()) as connection:
            latest = database.load_news(connection, day, datetime.now(UTC))
    except psycopg.Error as error:
        log.warning("no injury news, the database gave %s", type(error).__name__)
        return News()
    return News(
        known=latest.fresh,
        out=frozenset(map(plain_name, latest.out)),
        uncertain=frozenset(map(plain_name, latest.uncertain)),
        starters=frozenset(map(plain_name, latest.starters)),
    )


def make_forecast(settings: Settings, day: date, news: News | None = None) -> Forecast:
    """Refuses to predict from old stats, so a missed update cannot pass unnoticed."""
    seasons = list(range(settings.first_season, current_season(day) + 1))
    schedule = tables.load(settings.data_dir, "schedule", seasons[-1:])
    behind = quality.stale_days(schedule, day)
    if behind > 1:
        raise ValueError(f"stats are {behind} days behind, run `nba-picks stats` first")
    if behind == 1:
        log.warning("last night's games are not in the stats yet")
    return forecast(settings.data_dir, seasons, day, news or read_news(settings, day), behind)


def refresh_and_train(settings: Settings) -> None:
    refresh_stats(settings)
    try:
        make_forecast(settings, today())
    except ValueError as error:
        log.warning("no forecast: %s", error)
