"""The daily timetable."""

import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import polars as pl
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from nba_picks import collect
from nba_picks.config import Settings
from nba_picks.daily import days_behind, news_published, refresh_and_grade, today
from nba_picks.odds.propline import PropLine
from nba_picks.odds.the_odds_api import TheOddsApi
from nba_picks.service import control, pace
from nba_picks.service.live import Live
from nba_picks.service.trainer import Trainer
from nba_picks.stats import early, tables
from nba_picks.stats.hoopr import current_season
from nba_picks.storage import database
from nba_picks.tracking.tonight import Finals

log = logging.getLogger(__name__)
EASTERN = "America/New_York"
PRICES, SCORES = "injuries and prices", "live scores"


def training_hours(now: datetime, instructions: str) -> float:
    """The search for better settings only runs when control.txt asks for it.

    "train 2026-12-27 until 11" makes it go on until 11 AM that day. It used to run every
    night, but over 500 tries gained about 0.05%: see docs/EXPERIMENTS.md.
    """
    asked = re.search(rf"train {now.date()} until (\d\d?)\b", instructions)
    if not asked:
        return 0.0
    end = now.replace(hour=min(23, int(asked[1])), minute=0)
    return (end - now).total_seconds() / 3600


def build(settings: Settings, live: Live, trainer: Trainer) -> BackgroundScheduler:
    """Every job of the day, plus a catch-up run right away for whatever was missed."""
    if settings.propline_api_key is None:
        raise ValueError("PROPLINE_API_KEY is not set in .env")
    propline = PropLine(settings.propline_api_key.get_secret_value())
    scheduler = BackgroundScheduler(
        timezone=EASTERN,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
    )

    finals = Finals(propline, settings.data_dir)

    def every(job: Callable[[database.Connection], object], name: str, **when: str) -> None:
        def run() -> None:
            with database.opened(settings.database) as connection:
                job(connection)

        scheduler.add_job(run, CronTrigger(timezone=EASTERN, **when), id=name, name=name)

    # A pick needs a price under five minutes old. Injuries come right before the prices, so
    # that late news is in the forecast when the bets are rated.
    def prices(connection: database.Connection) -> None:
        collect.collect_odds(connection, propline, settings.data_dir)
        live.refresh()

    # The next two look every minute whether it is time, see pace.py.
    def news_and_prices(connection: database.Connection) -> None:
        now = datetime.now(UTC)
        if pace.due(
            now, pace.between_prices(now, [card.start for card in live.scores.cards], propline.left)
        ):
            collect.collect_injuries(connection, propline)
            prices(connection)

    every(news_and_prices, PRICES, hour="9-23", minute="*")

    def news_then_prices(connection: database.Connection) -> None:
        collect.collect_injuries(connection, propline)
        prices(connection)

    def at_night(connection: database.Connection) -> None:
        now = datetime.now(UTC)
        if now.minute == 40:
            news_then_prices(connection)
        elif pace.due(now, pace.at_night(now, propline.left)):
            prices(connection)

    every(at_night, "prices at night", hour="0-8", minute="*/10")

    # The last game of the night is over and its numbers are in: forecast the next day right
    # away. The first forecast from new stats also trains the model again.
    def settle(connection: database.Connection, now: datetime) -> None:
        before = nights()
        finals.check(connection, now, live.scores.is_over)
        if nights() != before:
            log.info("the night is complete, making the next forecasts")
            news_then_prices(connection)

    def nights() -> list[date]:
        path = tables.table_path(settings.data_dir, "schedule", current_season(today()))
        return early.nights(settings.data_dir, pl.read_parquet(path)) if path.exists() else []

    def scores(connection: database.Connection) -> None:
        now, board = datetime.now(UTC), live.scores
        hurry = any(card.close_finish for card in board.cards)
        gap = pace.between_scores(now, propline.left, hurry)
        if board.playing(now) and pace.due(now, gap):
            collect.collect_scores(propline, board, now)
            settle(connection, now)
        elif pace.due(now, 10):  # whatever could not be settled right after the game
            settle(connection, now)

    every(scores, SCORES, hour="0-3,11-23", minute="*")
    every(lambda c: collect.collect_lineups(c, propline), "lineups", hour="10-23", minute="8/20")

    if settings.the_odds_api_key is not None:
        # Three credits a call, five calls a day: about 465 of 500 credits a month.
        ontario = TheOddsApi(settings.the_odds_api_key.get_secret_value())
        every(
            lambda c: collect.collect_odds(c, ontario, settings.data_dir),
            "ontario lines",
            hour="12,15,17,18,19",
            minute="2",
        )

    # The day's requests expire at midnight UTC, so what is left just before then fetches the
    # player details of past games. They hardly change from one day to the next.
    def player_details() -> None:
        season = current_season(today())
        collect.collect_details(propline, settings.data_dir, season, propline.left - 70)

    scheduler.add_job(
        player_details,
        CronTrigger(hour=23, minute=45, timezone="UTC"),
        id="player details",
        name="player details",
    )

    # The source publishes last night's games once a day, around 7:30. Asking every other
    # minute gets them right away. The afternoon run picks up late corrections.
    def stats() -> None:
        refresh_and_grade(settings)
        live.refresh()

    def wait_for_stats() -> None:
        if days_behind(settings) and news_published(settings):
            stats()

    scheduler.add_job(
        wait_for_stats,
        CronTrigger(hour="6-12", minute="*/2", timezone=EASTERN),
        id="new results",
        name="new results",
        misfire_grace_time=100,
    )
    scheduler.add_job(
        stats,
        CronTrigger(hour=15, minute=0, timezone=EASTERN),
        id="stats",
        name="results check",
        misfire_grace_time=6 * 3600,
    )

    def train() -> None:
        hours = training_hours(datetime.now(ZoneInfo(EASTERN)), control.read())
        if hours > 0.5:
            trainer.start(hours)

    def catch_up() -> None:
        # The computer may have been off this morning, so start with everything fresh.
        refresh_and_grade(settings)
        with database.opened(settings.database) as connection:
            collect.collect_injuries(connection, propline)
            collect.collect_lineups(connection, propline)
            finals.check(connection, datetime.now(UTC), lambda *_: True)
            prices(connection)
        train()

    scheduler.add_job(catch_up, id="catch up", name="catch up", misfire_grace_time=None)
    return scheduler
