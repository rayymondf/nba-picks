"""PostgreSQL storage for everything that changes through the day."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from importlib.resources import files
from typing import Any

import psycopg
from psycopg import sql

from nba_picks.odds.feed import Poll
from nba_picks.odds.models import InjuryStatus, LineupSpot

Connection = psycopg.Connection[tuple[Any, ...]]


@dataclass(frozen=True)
class History:
    """A table that keeps one current row per key and closes it when a value changes."""

    table: str
    key: Sequence[str]
    values: Sequence[str]  # a change in any of these starts a new row
    carried: Sequence[str]  # refreshed in place


QUOTES = History(
    "odds_quotes",
    key=["source", "region", "event_id", "book", "market", "side", "player"],
    values=["line", "american", "suspended"],
    carried=["commence_time", "home_team", "away_team", "player_id", "seen_at"],
)
INJURIES = History(
    "injury_history",
    key=["player", "team"],
    values=["status", "official_status", "detail"],
    carried=["player_id", "status_since"],
)
LINEUPS = History(
    "lineup_history",
    key=["game_date", "team", "player"],
    values=["role", "status"],
    carried=["event_id", "player_id"],
)


def connect(url: str) -> Connection:
    """Autocommit, so each job's transaction is saved on its own as soon as it ends."""
    return psycopg.connect(url, autocommit=True)


def create_schema(connection: Connection) -> None:
    script = files("nba_picks.storage").joinpath("schema.sql").read_text()
    connection.execute(script.encode())


def _columns(names: Iterable[str], prefix: str = "") -> sql.Composed:
    return sql.SQL(", ").join(sql.SQL(prefix) + sql.Identifier(name) for name in names)


def save(
    connection: Connection, history: History, rows: list[dict[str, Any]], polled_at: datetime
) -> int:
    """Record one poll and return how many rows are new or changed.

    If a poll repeats a key, the last row wins.
    """
    columns = [*history.key, *history.values, *history.carried]
    latest = {tuple(row[k] for k in history.key): row for row in rows}
    names = {
        "table": sql.Identifier(history.table),
        "columns": _columns(columns),
        "same_key": sql.SQL(" AND ").join(
            sql.SQL("t.{0} = p.{0}").format(sql.Identifier(k)) for k in history.key
        ),
        "old": _columns(history.values, "t."),
        "new": _columns(history.values, "p."),
        "refresh": sql.SQL(", ").join(
            sql.SQL("{0} = p.{0}").format(sql.Identifier(c)) for c in history.carried
        ),
    }
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(
            sql.SQL(
                "CREATE TEMP TABLE polled ON COMMIT DROP AS SELECT {columns} FROM {table} LIMIT 0"
            ).format(**names)
        )
        with cursor.copy(sql.SQL("COPY polled ({columns}) FROM STDIN").format(**names)) as copy:
            for row in latest.values():
                copy.write_row([row[column] for column in columns])
        cursor.execute(
            sql.SQL(
                "UPDATE {table} t SET last_polled = %s, {refresh} FROM polled p "
                "WHERE t.is_current AND {same_key} AND ({old}) IS NOT DISTINCT FROM ({new})"
            ).format(**names),
            [polled_at],
        )
        cursor.execute(
            sql.SQL(
                "UPDATE {table} t SET is_current = false FROM polled p "
                "WHERE t.is_current AND {same_key} AND ({old}) IS DISTINCT FROM ({new})"
            ).format(**names)
        )
        cursor.execute(
            sql.SQL(
                "INSERT INTO {table} ({columns}, first_polled, last_polled) "
                "SELECT {columns}, %s, %s FROM polled p WHERE NOT EXISTS "
                "(SELECT 1 FROM {table} t WHERE t.is_current AND {same_key})"
            ).format(**names),
            [polled_at, polled_at],
        )
        changed = cursor.rowcount
        cursor.execute("DROP TABLE polled")
        return changed


def save_poll(connection: Connection, poll: Poll, polled_at: datetime) -> int:
    """Save prices, and mark bets the feed no longer offers as suspended.

    A missing bet is news in itself: books pull a player's props when they expect
    a lineup change. Only books present in this poll are judged, so an outage at
    one book is not mistaken for withdrawn bets.
    """
    rows = [quote.model_dump(mode="json") for quote in poll.quotes]
    offered = {tuple(row[k] for k in QUOTES.key) for row in rows}
    boards = {(row["source"], row["region"], row["event_id"], row["book"]) for row in rows}
    columns = [*QUOTES.key, *QUOTES.values, *QUOTES.carried]
    with connection.transaction():
        for source, region, event_id, book in sorted(boards):
            current = connection.execute(
                sql.SQL(
                    "SELECT {} FROM odds_quotes WHERE is_current AND NOT suspended AND source = %s "
                    "AND region = %s AND event_id = %s AND book = %s"
                ).format(_columns(columns)),
                [source, region, event_id, book],
            ).fetchall()
            for values in current:
                row = dict(zip(columns, values, strict=True))
                unsure = (event_id, book, row["market"]) in poll.unreadable
                if not unsure and tuple(row[k] for k in QUOTES.key) not in offered:
                    rows.append({**row, "suspended": True})
        return save(connection, QUOTES, rows, polled_at)


def save_injuries(connection: Connection, injuries: list[InjuryStatus], polled_at: datetime) -> int:
    """Save the full injury report; players no longer on it are marked cleared."""
    rows = [injury.model_dump() for injury in injuries]
    listed = {(row["player"], row["team"]) for row in rows}
    with connection.transaction():
        current = connection.execute(
            "SELECT player, team, player_id FROM injury_history "
            "WHERE is_current AND status <> 'cleared'"
        ).fetchall()
        rows += [
            {
                "player": player,
                "team": team,
                "player_id": player_id,
                "status": "cleared",
                "official_status": None,
                "detail": None,
                "status_since": polled_at,
            }
            for player, team, player_id in current
            if (player, team) not in listed
        ]
        return save(connection, INJURIES, rows, polled_at)


def save_lineups(connection: Connection, spots: list[LineupSpot], polled_at: datetime) -> int:
    """Save lineups; a player who leaves a team's published lineup is marked dropped."""
    rows = [spot.model_dump() for spot in spots]
    listed = {(row["game_date"], row["team"], row["player"]) for row in rows}
    published = {(row["game_date"], row["team"]) for row in rows}
    with connection.transaction():
        for game_date, team in sorted(published):
            current = connection.execute(
                "SELECT player, player_id, event_id, status FROM lineup_history WHERE is_current "
                "AND role <> 'dropped' AND game_date = %s AND team = %s",
                [game_date, team],
            ).fetchall()
            rows += [
                {
                    "game_date": game_date,
                    "team": team,
                    "player": player,
                    "player_id": player_id,
                    "event_id": event_id,
                    "role": "dropped",
                    "status": status,
                }
                for player, player_id, event_id, status in current
                if (game_date, team, player) not in listed
            ]
        return save(connection, LINEUPS, rows, polled_at)


def log_poll(
    connection: Connection, job: str, polled_at: datetime, rows: int, error: str | None = None
) -> None:
    connection.execute(
        "INSERT INTO poll_log (job, polled_at, rows, error) VALUES (%s, %s, %s, %s)",
        [job, polled_at, rows, error],
    )


@dataclass(frozen=True)
class LatestNews:
    fresh: bool  # whether the injury report was read lately
    out: set[str]
    uncertain: set[str]
    starters: set[str]


def load_news(connection: Connection, day: date, now: datetime) -> LatestNews:
    fresh = connection.execute(
        "SELECT count(*) FROM poll_log WHERE job = 'injuries' AND error IS NULL AND rows > 0 "
        "AND polled_at > %s",
        [now - timedelta(hours=3)],
    ).fetchone()
    out = connection.execute(
        "SELECT player FROM injury_history WHERE is_current "
        "AND lower(coalesce(official_status, status)) IN ('out', 'doubtful', 'suspension')"
    ).fetchall()
    out += connection.execute(
        "SELECT player FROM lineup_history WHERE is_current AND game_date = %s "
        "AND role = 'inactive'",
        [day],
    ).fetchall()
    uncertain = connection.execute(
        "SELECT player FROM injury_history WHERE is_current "
        "AND lower(coalesce(official_status, status)) IN "
        "('questionable', 'day_to_day', 'day-to-day', 'game_time_decision')"
    ).fetchall()
    starters = connection.execute(
        "SELECT player FROM lineup_history WHERE is_current AND game_date = %s "
        "AND role = 'starter'",
        [day],
    ).fetchall()
    return LatestNews(
        fresh=bool(fresh and fresh[0]),
        out={row[0] for row in out},
        uncertain={row[0] for row in uncertain},
        starters={row[0] for row in starters},
    )
