"""SQLite storage for everything that changes through the day."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from nba_picks.odds.feed import Poll
from nba_picks.odds.models import InjuryStatus, LineupSpot

Connection = sqlite3.Connection
KEEP = timedelta(days=3)  # long enough to grade picks against their last price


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


def connect(path: Path) -> Connection:
    """Opens the database file, creating it if needed. Safe to use from several threads."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, isolation_level=None, timeout=30)
    connection.execute("PRAGMA journal_mode = WAL")  # readers never wait for a writer
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.executescript(files("nba_picks.storage").joinpath("schema.sql").read_text("utf-8"))
    if connection.execute("PRAGMA user_version").fetchone()[0] < 1:
        _forget_live_closing_prices(connection)
    if "since" not in {row[1] for row in connection.execute("PRAGMA table_info(extra_lines)")}:
        connection.execute("ALTER TABLE extra_lines ADD COLUMN since text")  # until version 2.41
    return connection


def _forget_live_closing_prices(connection: Connection) -> None:
    """Until version 2.9, prices of extra lines were still updated during a game.

    The last of them was then taken for the closing price. The real one is lost.
    """
    decimal = "CASE WHEN american > 0 THEN 1 + american / 100.0 ELSE 1 - 100.0 / american END"
    same = " AND ".join(
        f"q.{column} = picks.{column}"
        for column in ("source", "region", "event_id", "book", "market", "side")
    )
    with transaction(connection):
        connection.execute(
            "UPDATE picks SET closing_line = NULL, closing_price = NULL, closing_chance = NULL "
            "WHERE closing_price IS NOT NULL AND feed_player IS NOT NULL AND NOT EXISTS ("
            f"SELECT 1 FROM odds_quotes q WHERE {same} AND q.player = picks.feed_player "
            "AND q.first_polled < picks.commence_time AND q.line = picks.closing_line "
            f"AND abs({decimal} - picks.closing_price) < 0.000001)"
        )
        connection.execute("PRAGMA user_version = 1")


@contextmanager
def opened(path: Path) -> Iterator[Connection]:
    connection = connect(path)
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction(connection: Connection) -> Iterator[None]:
    """Everything inside is saved together or not at all. May be nested."""
    inner = connection.in_transaction
    connection.execute("SAVEPOINT step" if inner else "BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        if inner:
            connection.execute("ROLLBACK TO step")
            connection.execute("RELEASE step")
        else:
            connection.execute("ROLLBACK")
        raise
    connection.execute("RELEASE step" if inner else "COMMIT")


def stamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return stamp(value)
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if isinstance(value, StrEnum) else value


def save(
    connection: Connection, history: History, rows: list[dict[str, Any]], polled_at: datetime
) -> int:
    """Record one poll and return how many rows are new or changed.

    If a poll repeats a key, the last row wins.
    """
    columns = [*history.key, *history.values, *history.carried]
    latest = {
        tuple(row[k] for k in history.key): row
        for row in ({c: _plain(row[c]) for c in columns} for row in rows)
    }
    where = " AND ".join(f"{k} = ?" for k in history.key)
    find = (
        f"SELECT id, {', '.join(history.values)} FROM {history.table} WHERE is_current AND {where}"
    )
    refresh = ", ".join(f"{c} = ?" for c in history.carried)
    now, changed = stamp(polled_at), 0
    with transaction(connection):
        for key, row in latest.items():
            current = connection.execute(find, key).fetchone()
            if current and list(current[1:]) == [row[v] for v in history.values]:
                connection.execute(
                    f"UPDATE {history.table} SET last_polled = ?, {refresh} WHERE id = ?",
                    [now, *(row[c] for c in history.carried), current[0]],
                )
                continue
            if current:
                connection.execute(
                    f"UPDATE {history.table} SET is_current = 0 WHERE id = ?", [current[0]]
                )
            connection.execute(
                f"INSERT INTO {history.table} ({', '.join(columns)}, first_polled, last_polled) "
                f"VALUES ({', '.join('?' * (len(columns) + 2))})",
                [*(row[c] for c in columns), now, now],
            )
            changed += 1
    return changed


def save_poll(connection: Connection, poll: Poll, polled_at: datetime) -> int:
    """Save prices, and mark bets the feed no longer offers as suspended.

    A missing bet is news in itself: books pull a player's props when they expect
    a lineup change. Only books present in this poll are judged, so an outage at
    one book is not mistaken for withdrawn bets.
    """
    # A price after tip-off is for the rest of the game, which is another bet.
    poll = replace(poll, quotes=[quote for quote in poll.quotes if quote.commence_time > polled_at])
    rows = [quote.model_dump() for quote in poll.quotes if not quote.extra]
    offered = {tuple(row[k] for k in QUOTES.key) for row in rows}
    boards = {(row["source"], row["region"], row["event_id"], row["book"]) for row in rows}
    columns = [*QUOTES.key, *QUOTES.values, *QUOTES.carried]
    with transaction(connection):
        save_extras(connection, poll, polled_at)
        for source, region, event_id, book in sorted(boards):
            current = connection.execute(
                f"SELECT {', '.join(columns)} FROM odds_quotes WHERE is_current AND NOT suspended "
                "AND source = ? AND region = ? AND event_id = ? AND book = ?",
                [source, region, event_id, book],
            ).fetchall()
            for values in current:
                row = dict(zip(columns, values, strict=True))
                unsure = (event_id, book, row["market"]) in poll.unreadable
                if not unsure and tuple(row[k] for k in QUOTES.key) not in offered:
                    rows.append({**row, "suspended": True})
        return save(connection, QUOTES, rows, polled_at)


def save_extras(connection: Connection, poll: Poll, polled_at: datetime) -> None:
    """Keep the last price of every extra line. One that is gone simply stops being updated."""
    now = stamp(polled_at)
    rows = [
        (
            quote.source, quote.region, quote.event_id, stamp(quote.commence_time),
            quote.home_team, quote.away_team, quote.book, quote.market.value, quote.side.value,
            quote.player, quote.line, quote.american, stamp(quote.seen_at), now, now,
        )
        for quote in poll.quotes
        if quote.extra and not quote.suspended
    ]  # fmt: skip
    with transaction(connection):
        connection.execute(
            "DELETE FROM extra_lines WHERE commence_time < ?", [stamp(polled_at - KEEP)]
        )
        connection.executemany(
            f"INSERT INTO extra_lines VALUES ({', '.join('?' * 15)}) ON CONFLICT DO UPDATE SET "
            "since = CASE WHEN american = excluded.american THEN coalesce(since, excluded.since) "
            "ELSE excluded.since END, american = excluded.american, seen_at = excluded.seen_at, "
            "last_polled = excluded.last_polled, commence_time = excluded.commence_time",
            rows,
        )


def thin_out(connection: Connection, now: datetime) -> int:
    """Keep only the first and last price before tip-off of past games.

    That is what testing against real prices needs. Every change in between would add
    several gigabytes a season. Returns how many rows were removed.
    """
    with transaction(connection):
        return connection.execute(
            """
            DELETE FROM odds_quotes WHERE commence_time < ? AND id NOT IN (
                SELECT min(id) FROM odds_quotes
                GROUP BY source, region, event_id, book, market, side, player
                UNION ALL
                SELECT max(id) FROM odds_quotes WHERE first_polled < commence_time
                GROUP BY source, region, event_id, book, market, side, player
            )
            """,
            [stamp(now - KEEP)],
        ).rowcount


def save_injuries(connection: Connection, injuries: list[InjuryStatus], polled_at: datetime) -> int:
    """Save the full injury report; players no longer on it are marked cleared."""
    rows = [injury.model_dump() for injury in injuries]
    listed = {(row["player"], row["team"]) for row in rows}
    with transaction(connection):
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
    with transaction(connection):
        for game_date, team in sorted(published):
            current = connection.execute(
                "SELECT player, player_id, event_id, status FROM lineup_history WHERE is_current "
                "AND role <> 'dropped' AND game_date = ? AND team = ?",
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
        "INSERT INTO poll_log (job, polled_at, rows, error) VALUES (?, ?, ?, ?)",
        [job, stamp(polled_at), rows, error],
    )


ABSENT = "'out', 'doubtful', 'suspension'"
UNCERTAIN = "'questionable', 'day_to_day', 'day-to-day', 'game_time_decision'"


@dataclass(frozen=True)
class LatestNews:
    fresh: bool  # whether the injury report was read lately
    out: set[str]
    uncertain: set[str]
    doubted: set[str]  # uncertain at any time since the evening before
    starters: set[str]
    confirmed: set[str]  # starters named by their own team
    teams: dict[str, str]  # of everyone in a lineup


def load_news(connection: Connection, day: date, now: datetime) -> LatestNews:
    fresh = connection.execute(
        "SELECT count(*) FROM poll_log WHERE job = 'injuries' AND error IS NULL AND rows > 0 "
        "AND polled_at > ?",
        [stamp(now - timedelta(hours=3))],
    ).fetchone()
    # The league's report wins, but overnight it is still the one of the last game. A player who
    # was ruled out since then really is out, although that old report calls him available.
    evening = datetime.combine(day - timedelta(days=1), time(22), ZoneInfo("America/New_York"))
    out = connection.execute(
        "SELECT player FROM injury_history WHERE is_current "
        f"AND (lower(coalesce(official_status, status)) IN ({ABSENT}) "
        f"OR (lower(status) IN ({ABSENT}) AND status_since >= ?))",
        [stamp(evening)],
    ).fetchall()
    out += connection.execute(
        "SELECT player FROM lineup_history WHERE is_current AND game_date = ? "
        "AND role = 'inactive'",
        [day.isoformat()],
    ).fetchall()
    uncertain = connection.execute(
        "SELECT player FROM injury_history WHERE is_current "
        "AND lower(coalesce(official_status, status)) IN "
        f"({UNCERTAIN})"
    ).fetchall()
    # Teams first report by 5 PM Eastern on the day before a game.
    reported = datetime.combine(day - timedelta(days=1), time(17), ZoneInfo("America/New_York"))
    doubted = connection.execute(
        "SELECT DISTINCT player FROM injury_history WHERE last_polled >= ? "
        f"AND lower(coalesce(official_status, status)) IN ('doubtful', {UNCERTAIN})",
        [stamp(reported)],
    ).fetchall()
    starters = connection.execute(
        "SELECT player, status FROM lineup_history WHERE is_current AND game_date = ? "
        "AND role = 'starter'",
        [day.isoformat()],
    ).fetchall()
    teams = connection.execute(
        "SELECT player, team FROM lineup_history WHERE is_current AND game_date = ? "
        "AND role <> 'dropped'",
        [day.isoformat()],
    ).fetchall()
    return LatestNews(
        fresh=bool(fresh and fresh[0]),
        out={row[0] for row in out},
        uncertain={row[0] for row in uncertain},
        doubted={row[0] for row in doubted},
        starters={row[0] for row in starters},
        confirmed={row[0] for row in starters if row[1] == "confirmed"},
        teams={row[0]: row[1] for row in teams},
    )
