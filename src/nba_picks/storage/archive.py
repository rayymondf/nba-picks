"""Past prices in small files, one for each day of games, to test new ways to pick.

The database only keeps them for a few days, because every change of a season would make it slow.
"""

import logging
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl

from nba_picks.files import replacing
from nba_picks.storage.database import Connection, stamp

log = logging.getLogger(__name__)
EASTERN = ZoneInfo("America/New_York")
LOOK_BACK = 14  # days, in case the computer was off for a while

SAME = "source, region, event_id, commence_time, home_team, away_team, book, market, side, player"
CHANGES = f"""
    SELECT {SAME}, line, american, suspended, first_polled, last_polled, 0 AS extra
    FROM odds_quotes WHERE commence_time >= ? AND commence_time < ? AND first_polled < commence_time
"""
LAST_PRICES = f"""
    SELECT {SAME}, line, american, 0, last_polled, last_polled, 1
    FROM extra_lines WHERE commence_time >= ? AND commence_time < ? AND last_polled < commence_time
"""
SCHEMA = {
    **dict.fromkeys(SAME.split(", "), pl.String),
    "line": pl.Float64,
    "american": pl.Int64,
    "suspended": pl.Int64,
    "first_polled": pl.String,
    "last_polled": pl.String,
    "extra": pl.Int64,
}


def save_past_days(connection: Connection, folder: Path, now: datetime) -> list[date]:
    """Writes each finished day that has no file yet, before the database forgets its changes."""
    today = now.astimezone(EASTERN).date()
    saved = []
    for back in range(LOOK_BACK, 0, -1):
        day = today - timedelta(days=back)
        path = folder / f"{day}.parquet"
        if not path.exists() and _save(connection, path, day):
            saved.append(day)
    return saved


def _save(connection: Connection, path: Path, day: date) -> bool:
    limits = [
        stamp(datetime.combine(each, time(), EASTERN).astimezone(UTC))
        for each in (day, day + timedelta(days=1))
    ]
    found = connection.execute(f"{CHANGES} UNION ALL {LAST_PRICES}", [*limits, *limits])
    rows = pl.DataFrame(found.fetchall(), schema=SCHEMA, orient="row")
    if rows.is_empty():
        return False
    times = pl.col("commence_time", "first_polled", "last_polled")
    rows = rows.with_columns(
        times.str.to_datetime(time_unit="ms", time_zone="UTC"),
        pl.col("suspended", "extra").cast(pl.Boolean),
        pl.col("line").cast(pl.Float32),
        pl.col("american").cast(pl.Int32),
    ).sort("event_id", "market", "player", "book", "side", "extra", "first_polled")
    with replacing(path) as draft:
        rows.write_parquet(draft, compression="zstd", compression_level=9)
    log.info("kept %s prices of %s, %.1f MB", len(rows), day, path.stat().st_size / 1e6)
    return True
