"""Settle picks within minutes of the final whistle.

The full box scores, which the model learns from, are published the next morning. PropLine has
nearly every number of a finished game right away. They settle tonight's bets and go into the
forecasts of the next day. The morning's files then confirm or correct them.
"""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import polars as pl

from nba_picks.odds.feed import FeedError
from nba_picks.stats import early, tables
from nba_picks.stats.hoopr import current_season
from nba_picks.stats.names import plain_name
from nba_picks.storage.database import Connection, stamp
from nba_picks.tracking.diary import settle_safely
from nba_picks.tracking.forecasts import grade_forecasts
from nba_picks.tracking.grade import grade
from nba_picks.tracking.pairs import grade_pairs

log = logging.getLogger(__name__)

SHORTEST_GAME = timedelta(hours=2)
GIVE_UP = timedelta(hours=20)  # by then the morning's files are there
STATS = {
    "minutes": "minutes",
    "points": "pts",
    "rebounds": "reb",
    "assists": "ast",
    "threes": "fg3m",
    "steals": "stl",
    "blocks": "blk",
    "turnovers": "tov",
}


Over = Callable[[str, datetime, datetime], bool]


class Results(Protocol):
    def result(self, event_id: str) -> Any: ...


class Finals:
    def __init__(self, feed: Results, data_dir: Path) -> None:
        self._feed = feed
        self._data_dir = data_dir
        self._done: set[str] = set()

    def check(self, connection: Connection, now: datetime, over: Over = lambda *_: True) -> int:
        """Ask for every game that may be over. Returns how many were settled.

        `over` can rule a game out, which saves a request.
        """
        settled = 0
        for event, game, day, start, waiting in connection.execute(
            "SELECT event_id, game_id, day, min(commence_time), sum(waiting) FROM ("
            "SELECT event_id, game_id, day, commence_time, graded_at IS NULL AS waiting FROM picks "
            "UNION ALL SELECT event_id, game_id, day, commence_time, graded_at IS NULL FROM pairs "
            "UNION ALL SELECT event_id, game_id, day, commence_time, result IS NULL "
            "FROM placed_bets WHERE event_id IS NOT NULL) "
            "WHERE commence_time BETWEEN ? AND ? GROUP BY 1, 2, 3",
            [stamp(now - GIVE_UP), stamp(now - SHORTEST_GAME)],
        ).fetchall():
            if event in self._done or not (waiting or self._new(game, day)):
                continue
            if not over(event, datetime.fromisoformat(start), now):
                continue
            try:
                payload = self._feed.result(event)
                box = final_box(payload, game, _players(connection, game))
            except (FeedError, KeyError, TypeError, ValueError) as error:
                # One odd reply must not keep the other games from being settled.
                log.warning("no result yet for game %s: %s: %s", game, type(error).__name__, error)
                continue
            if box is None:
                continue
            picks = grade(connection, box, now, early=True)
            forecasts = grade_forecasts(connection, box, now, early=True)
            pairs = grade_pairs(connection, box, now, early=True)
            log.info(
                "game %s is over: %s picks, %s forecasts and %s pairs settled",
                game, picks, forecasts, pairs,
            )  # fmt: skip
            self._keep(connection, payload, game, day)
            settle_safely(connection, box, now, early=True)
            self._done.add(event)
            settled += 1
        return settled

    def _schedule(self, day: str) -> pl.DataFrame:
        season = current_season(date.fromisoformat(day))
        path = tables.table_path(self._data_dir, "schedule", season)
        return pl.read_parquet(path) if path.exists() else pl.DataFrame()

    def _new(self, game: int, day: str) -> bool:
        """Whether the stats behind the forecasts do not have this game yet."""
        schedule = self._schedule(day)
        return (
            not schedule.is_empty()
            and not early.known(self._data_dir, game)
            and schedule.filter((pl.col("game_id") == game) & ~pl.col("completed")).height == 1
        )

    def _keep(self, connection: Connection, payload: Any, game: int, day: str) -> None:
        """Save the whole box score, for the forecasts of the next day."""
        if not self._new(game, day):
            return
        [row] = self._schedule(day).filter(pl.col("game_id") == game).to_dicts()
        lineup: dict[str, set[str]] = {"starter": set(), "bench": set()}
        for player, role in connection.execute(
            "SELECT player, role FROM lineup_history WHERE is_current AND game_date = ? "
            "AND status = 'confirmed' AND role IN ('starter', 'bench')",
            [day],
        ):
            lineup[role].add(plain_name(player))
        try:
            box = tables.load(self._data_dir, "player_games", [row["season"]])
            rows = early.build(payload, row, box, lineup["starter"], lineup["bench"])
        except (KeyError, TypeError, ValueError, pl.exceptions.PolarsError) as error:
            log.warning("game %s waits for the full stats: %s", game, type(error).__name__)
            return
        if rows is None:
            log.warning("game %s waits for the full stats: its numbers don't add up", game)
        else:
            early.save(self._data_dir, game, rows)


def _players(connection: Connection, game: int) -> dict[str, int]:
    """Our id for everyone we have a bet or a forecast on, by the feed's own spelling."""
    rows = connection.execute(
        "SELECT player, player_id FROM forecasts WHERE game_id = ? UNION "
        "SELECT feed_player, player_id FROM picks WHERE game_id = ? AND player_id IS NOT NULL "
        "UNION SELECT feed_player, player_id FROM pairs WHERE game_id = ?",
        [game, game, game],
    )
    return {plain_name(name): player for name, player in rows}


def final_box(payload: Any, game: int, players: dict[str, int]) -> pl.DataFrame | None:
    """The finished game in the shape of our box scores, or nothing if it is not all there."""
    if payload["status"] != "final" or payload["home_score"] is None:
        return None
    found: dict[str, dict[str, float]] = {}
    for row in payload["stats"]:
        if row["player_name"] and row["stat_type"] in STATS and row["stat_value"] is not None:
            person = found.setdefault(plain_name(row["player_name"]), {})
            person[STATS[row["stat_type"]]] = float(row["stat_value"])
    everyone = [person for person in found.values() if len(person) == len(STATS)]
    # The score can be final before every player's numbers are.
    if sum(person["pts"] for person in everyone) != payload["home_score"] + payload["away_score"]:
        return None
    rows = [
        # The game's result is read from the home side, so every row carries that view.
        {"game_id": game, "player_id": players[name], "is_home": True}
        | {"team_score": payload["home_score"], "opponent_score": payload["away_score"]}
        | person
        for name, person in found.items()
        if name in players and len(person) == len(STATS)
    ]
    return pl.DataFrame(rows) if rows else None
