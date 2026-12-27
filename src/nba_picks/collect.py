"""Collection jobs: fetch, keep the raw reply, store, and record the outcome."""

import gzip
import json
import logging
import shutil
import sqlite3
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from nba_picks.odds.feed import FeedError, OddsFeed
from nba_picks.odds.propline import PropLine
from nba_picks.stats import details, tables
from nba_picks.stats.names import nickname
from nba_picks.storage import database

log = logging.getLogger(__name__)
ARCHIVE_DAYS = 3


def archive(data_dir: Path, name: str, polled_at: datetime, payload: Any) -> None:
    """Keep the replies of the last few days, so parsing mistakes can be fixed."""
    folder = data_dir / "raw" / "odds" / name / f"{polled_at:%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    with gzip.open(folder / f"{polled_at:%H%M%S}.json.gz", "wt", encoding="utf-8") as out:
        json.dump(payload, out)
    days = sorted(folder.parent.iterdir())
    for old in days[:-ARCHIVE_DAYS]:
        shutil.rmtree(old, ignore_errors=True)


def _run(
    connection: database.Connection, job: str, work: Callable[[datetime], tuple[int, int]]
) -> int:
    """Run one job. A failure undoes that job only, is recorded, and does not raise."""
    polled_at = datetime.now(UTC)
    try:
        with database.transaction(connection):
            received, changed = work(polled_at)
    except (FeedError, KeyError, TypeError, ValueError, sqlite3.Error) as error:
        # KeyError, TypeError and ValueError mean the feed changed its format.
        log.error("%s failed: %s: %s", job, type(error).__name__, error)
        database.log_poll(connection, job, polled_at, 0, f"{type(error).__name__}: {error}")
        return 0
    log.info("%s: %s rows received, %s new or changed", job, received, changed)
    database.log_poll(connection, job, polled_at, received)
    return received


def collect_odds(connection: database.Connection, feed: OddsFeed, data_dir: Path) -> int:
    def work(polled_at: datetime) -> tuple[int, int]:
        payload = feed.fetch()
        archive(data_dir, feed.name, polled_at, payload)
        poll = feed.parse(payload)
        return len(poll.quotes), database.save_poll(connection, poll, polled_at)

    return _run(connection, f"odds:{feed.name}", work)


def collect_injuries(connection: database.Connection, feed: PropLine) -> int:
    def work(polled_at: datetime) -> tuple[int, int]:
        injuries = feed.injuries()
        if not injuries:
            # The league always has injured players, so an empty report is a fault.
            raise FeedError("the injury report came back empty")
        return len(injuries), database.save_injuries(connection, injuries, polled_at)

    return _run(connection, "injuries", work)


def collect_lineups(connection: database.Connection, feed: PropLine) -> int:
    def work(polled_at: datetime) -> tuple[int, int]:
        spots = feed.lineups()
        return len(spots), database.save_lineups(connection, spots, polled_at)

    return _run(connection, "lineups", work)


def collect_details(feed: PropLine, data_dir: Path, season: int, most: int) -> int:
    """Add the player details of up to `most` finished games, newest first."""
    box = tables.load(data_dir, "player_games", [season])
    events: dict[tuple[date, str], str] = {}
    reached = date.max
    added = 0
    try:
        for game, day, home in (
            details.missing(data_dir, season)
            .head(max(most, 0))
            .select("game_id", "game_date", "home_name")
            .iter_rows()
        ):
            if day < reached:
                reached = day - timedelta(days=29)
                events |= details.event_ids(feed.finished(reached, day + timedelta(days=1)))
            event = events.get((day, nickname(home)))
            if event is None:
                continue
            rows = details.build(feed.result(event), game, box)
            if not rows.is_empty():
                details.add(data_dir, season, game, rows)
                added += 1
    except (FeedError, KeyError, TypeError, ValueError) as error:
        log.warning("player details stopped early: %s: %s", type(error).__name__, error)
    log.info("player details: added %s games", added)
    return added
