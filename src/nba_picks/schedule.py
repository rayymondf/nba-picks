"""The daily timetable."""

import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from nba_picks.config import Settings
from nba_picks.daily import refresh_and_grade
from nba_picks.odds import collect
from nba_picks.odds.propline import PropLine
from nba_picks.odds.the_odds_api import TheOddsApi
from nba_picks.service.live import Live
from nba_picks.storage import database

log = logging.getLogger(__name__)
EASTERN = "America/New_York"


def build(settings: Settings, live: Live) -> BackgroundScheduler:
    """Every job of the day, plus a catch-up run right away for whatever was missed."""
    if settings.propline_api_key is None:
        raise ValueError("PROPLINE_API_KEY is not set in .env")
    propline = PropLine(settings.propline_api_key.get_secret_value())
    scheduler = BackgroundScheduler(
        timezone=EASTERN,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
    )

    def every(job: Callable[[database.Connection], object], name: str, **when: str) -> None:
        def run() -> None:
            with database.opened(settings.database) as connection:
                job(connection)

        scheduler.add_job(run, CronTrigger(timezone=EASTERN, **when), id=name, name=name)

    # PropLine allows 1,000 requests a day. These three jobs use about 400. A pick needs a
    # price under five minutes old.
    def prices(connection: database.Connection) -> None:
        collect.collect_odds(connection, propline, settings.data_dir)
        live.refresh()

    every(prices, "odds", hour="10-23", minute="*/3")
    every(lambda c: collect.collect_injuries(c, propline), "injuries", hour="9-23", minute="5/10")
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

    # The source publishes last night's games around 7:30. The afternoon run picks up
    # late files and corrections before the evening's games.
    def stats() -> None:
        refresh_and_grade(settings)
        live.refresh()

    scheduler.add_job(
        stats,
        CronTrigger(hour="8,15", minute=0, timezone=EASTERN),
        id="stats",
        name="stats",
        misfire_grace_time=6 * 3600,
    )

    def catch_up() -> None:
        # The computer may have been off this morning, so start with everything fresh.
        refresh_and_grade(settings)
        with database.opened(settings.database) as connection:
            collect.collect_injuries(connection, propline)
            collect.collect_lineups(connection, propline)
            prices(connection)

    scheduler.add_job(catch_up, id="catch up", name="catch up", misfire_grace_time=None)
    return scheduler
