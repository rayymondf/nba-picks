"""Collection jobs: fetch, keep the raw reply, store, and record the outcome."""

import gzip
import json
import logging
import shutil
import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from nba_picks.odds.feed import FeedError, OddsFeed
from nba_picks.odds.propline import PropLine
from nba_picks.stats import details, tables
from nba_picks.stats.names import nickname
from nba_picks.storage import database

log = logging.getLogger(__name__)
ARCHIVED = 20  # an hour of prices


def archive(data_dir: Path, name: str, polled_at: datetime, payload: Any) -> None:
    """Keep the last few replies, so parsing mistakes can be fixed."""
    folder = data_dir / "raw" / "odds" / name
    folder.mkdir(parents=True, exist_ok=True)
    # The lightest compression: the usual one took longer than all other work on a reply.
    with gzip.open(folder / f"{polled_at:%Y-%m-%d-%H%M%S}.json.gz", "wb", compresslevel=1) as out:
        out.write(json.dumps(payload).encode())
    for old in sorted(folder.glob("*.json.gz"))[:-ARCHIVED]:
        old.unlink(missing_ok=True)
    for day in filter(Path.is_dir, folder.iterdir()):  # version 2.7 kept whole days
        shutil.rmtree(day, ignore_errors=True)


def _run(
    connection: database.Connection, job: str, work: Callable[[datetime], tuple[int, int]]
) -> int:
    """Run one job. A failure undoes that job only, is recorded, and does not raise."""
    polled_at = datetime.now(UTC)
    try:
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


class Board(Protocol):
    """What `service/scoreboard.py` offers to the jobs."""

    @property
    def cards(self) -> Sequence[Any]: ...
    def update(self, payload: Any, now: datetime) -> None: ...
    def update_players(self, game_id: int, payload: Any) -> bool: ...


def collect_scores(feed: PropLine, board: Board, now: datetime) -> None:
    """One request for all scores, and one for the players of each game after every quarter."""
    try:
        board.update(feed.scores(), now)
        for card in board.cards:
            if card.wants_numbers:
                board.update_players(card.game_id, feed.result(card.event))
    except (FeedError, KeyError, TypeError, ValueError) as error:
        log.warning("live scores: %s: %s", type(error).__name__, error)
