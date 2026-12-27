"""The daily timetable. Runs until stopped with Ctrl+C."""

import logging
from collections.abc import Callable

import psycopg
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from nba_picks.config import Settings
from nba_picks.odds import collect
from nba_picks.odds.propline import PropLine
from nba_picks.odds.the_odds_api import TheOddsApi
from nba_picks.stats.refresh import refresh_stats
from nba_picks.storage import database

log = logging.getLogger(__name__)
EASTERN = "America/New_York"


def build(settings: Settings) -> BlockingScheduler:
    if settings.propline_api_key is None:
        raise ValueError("PROPLINE_API_KEY is not set in .env")
    propline = PropLine(settings.propline_api_key.get_secret_value())
    scheduler = BlockingScheduler(
        timezone=EASTERN,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
    )

    def every(job: Callable[[database.Connection], object], name: str, **when: str) -> None:
        def run() -> None:
            with psycopg.connect(settings.database_url.get_secret_value()) as connection:
                job(connection)

        scheduler.add_job(run, CronTrigger(timezone=EASTERN, **when), id=name, name=name)

    # PropLine allows 1,000 requests a day. These three jobs use about 250.
    every(
        lambda c: collect.collect_odds(c, propline, settings.data_dir),
        "odds",
        hour="10-23",
        minute="*/10",
    )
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

    scheduler.add_job(
        lambda: refresh_stats(settings),
        CronTrigger(hour=8, minute=0, timezone=EASTERN),
        id="stats",
        name="stats",
        misfire_grace_time=6 * 3600,
    )
    return scheduler
