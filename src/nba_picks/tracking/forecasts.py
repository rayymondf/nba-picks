"""Compare every forecast with what happened, each morning.

Picks are few, so their record takes weeks to mean anything. The board has about 200 player
lines a night, which shows much sooner whether the chances are honest, and whether they are
closer to the truth than the sportsbooks' own.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from math import sqrt

import numpy as np
import polars as pl

from nba_picks.model.features import with_combos
from nba_picks.odds.models import Market, Side
from nba_picks.rating.board import Board
from nba_picks.rating.judge import STAT_OF
from nba_picks.rating.picks import Pick
from nba_picks.storage.database import Connection, stamp, transaction
from nba_picks.tracking.grade import RECHECK
from nba_picks.tracking.log import VERSION


def log_forecasts(
    connection: Connection, day: str, board: Board, picks: Iterable[Pick], now: datetime
) -> int:
    """Save our chance at each player's main line: the one most books offer, nearest to even."""
    found: dict[tuple[int, int, Market], dict[float, Pick]] = defaultdict(dict)
    for pick in picks:
        bet = pick.bet
        if bet.side is not Side.OVER or not bet.player_id or not bet.line:
            continue
        if bet.market in STAT_OF and board.origins[bet, pick.offer.book].main:
            found[bet.game_id, bet.player_id, bet.market][bet.line] = pick
    rows = []
    for (game, player, market), lines in found.items():
        pick = max(
            lines.values(),
            key=lambda each: (each.offer.others, -abs((each.offer.market_chance or 0) - 0.5)),
        )
        origin = board.origins[pick.bet, pick.offer.book]
        if origin.commence_time <= now:
            continue
        rows.append(
            [
                day, game, player, market.value, origin.player, VERSION, stamp(now),
                stamp(origin.commence_time), pick.bet.line,
                pick.judgment.chance / (1 - pick.judgment.push), pick.offer.market_chance,
                pick.judgment.expected,
            ]
        )  # fmt: skip
    with transaction(connection):
        connection.executemany(
            "INSERT OR REPLACE INTO forecasts (day, game_id, player_id, market, player, version, "
            "made_at, commence_time, line, chance, market_chance, expected) "
            f"VALUES ({', '.join('?' * 12)})",
            rows,
        )
    return len(rows)


def grade_forecasts(
    connection: Connection, box: pl.DataFrame, now: datetime, early: bool = False
) -> int:
    """Fill in what happened, for every game that is now in the box scores.

    Works like `grade`: an early box settles only who is in it, and the full one corrects it.
    """
    waiting = connection.execute(
        "SELECT day, game_id, player_id, market, graded_at, actual FROM forecasts "
        "WHERE graded_at IS NULL OR (NOT ? AND commence_time > ?)",
        [early, stamp(now - RECHECK)],
    ).fetchall()
    finished = set(box["game_id"].to_list())
    played = with_combos(box.filter(pl.col("minutes") > 0))
    results = {
        (game, player): dict(zip(STAT_OF.values(), stats, strict=True))
        for game, player, *stats in played.select(
            "game_id", "player_id", *STAT_OF.values()
        ).iter_rows()
    }
    rows, new = [], 0
    for day, game, player, market, graded, before in waiting:
        result = results.get((game, player))
        if game not in finished or (early and result is None):
            continue
        actual = None if result is None else float(result[STAT_OF[Market(market)]])
        if graded is None or actual != before:
            rows.append([actual, stamp(now), day, game, player, market])
            new += graded is None
    with transaction(connection):
        connection.executemany(
            "UPDATE forecasts SET actual = ?, graded_at = ? "
            "WHERE day = ? AND game_id = ? AND player_id = ? AND market = ?",
            rows,
        )
    return new


FEWEST_GAMES = 5  # to say anything about luck


@dataclass(frozen=True)
class Accuracy:
    """`gain` compares two errors: positive means our chances were closer to what happened."""

    lines: int
    right: int  # the side we thought likelier happened
    expected_right: float
    miss: float  # average distance between forecast and result
    line_miss: float  # the same for the sportsbooks' line
    gain: float | None  # share by which our error is smaller than the sportsbooks'
    gain_error: float | None  # one standard error, empty while there are too few games


def _error(chance: np.ndarray, over: np.ndarray) -> np.ndarray:
    """Log loss: small when the chance was high and it happened."""
    chance = np.clip(chance, 0.001, 0.999)
    result: np.ndarray = -np.where(over, np.log(chance), np.log(1 - chance))
    return result


def _accuracy(rows: pl.DataFrame) -> Accuracy:
    chance, over = rows["chance"].to_numpy(), (rows["actual"] > rows["line"]).to_numpy()
    likelier = np.maximum(chance, 1 - chance)
    gain, error = None, None
    priced = rows.filter(pl.col("market_chance").is_not_null())
    if len(priced) > 1:
        won = (priced["actual"] > priced["line"]).to_numpy()
        theirs = _error(priced["market_chance"].to_numpy(), won)
        difference = theirs - _error(priced["chance"].to_numpy(), won)
        gain = float(difference.mean() / theirs.mean())
        # Bets on one game share its luck, so games are the unit.
        games = priced.with_columns(off=pl.Series(difference - difference.mean()))
        shared = games.group_by("game_id").agg(pl.col("off").sum())["off"].to_numpy()
        if len(shared) >= FEWEST_GAMES:
            error = float(sqrt((shared**2).sum()) / theirs.sum())
    return Accuracy(
        lines=len(rows),
        right=int(((chance >= 0.5) == over).sum()),
        expected_right=float(likelier.sum()),
        miss=float((rows["actual"] - rows["expected"]).abs().mean() or 0),  # type: ignore[arg-type]
        line_miss=float((rows["actual"] - rows["line"]).abs().mean() or 0),  # type: ignore[arg-type]
        gain=gain,
        gain_error=error,
    )


@dataclass(frozen=True)
class Band:
    predicted: float
    happened: float
    lines: int


@dataclass(frozen=True)
class Morning:
    """The scoreboard for every graded forecast."""

    total: Accuracy | None
    days: dict[str, Accuracy]
    markets: dict[str, Accuracy]
    bands: list[Band]  # in each band of chances, how often it happened
    surprises: list[dict[str, object]]  # the last day's biggest misses
    waiting: int


def morning(connection: Connection, days: int = 30) -> Morning:
    cursor = connection.execute(
        "SELECT day, game_id, market, player, line, chance, market_chance, expected, actual, "
        "graded_at "
        "FROM forecasts ORDER BY day"
    )
    names = [column[0] for column in cursor.description]
    numbers = ["line", "chance", "market_chance", "expected", "actual"]
    rows = pl.DataFrame(
        cursor.fetchall(), schema=names, orient="row", infer_schema_length=None
    ).with_columns(pl.col(numbers).cast(pl.Float64))
    waiting = int(rows["graded_at"].is_null().sum())
    # A tie decides nothing.
    rows = rows.filter(pl.col("actual").is_not_null() & (pl.col("actual") != pl.col("line")))
    if rows.is_empty():
        return Morning(None, {}, {}, [], [], waiting)
    recent = sorted(rows["day"].unique().to_list())[-days:]
    over = (pl.col("actual") > pl.col("line")).cast(pl.Float64)
    # Both sides of each line are counted, so 30% over and 70% under are one statement.
    sides = pl.concat(
        [
            rows.select(chance=pl.col("chance"), won=over),
            rows.select(chance=1 - pl.col("chance"), won=1 - over),
        ]
    ).filter(pl.col("chance") >= 0.5)
    bands = (
        sides.with_columns(band=(pl.col("chance") * 20).floor())
        .group_by("band")
        .agg(pl.col("chance").mean(), pl.col("won").mean(), pl.len())
        .sort("band")
    )
    last = rows.filter(pl.col("day") == recent[-1])
    worst = last.with_columns(
        surprise=pl.when(pl.col("actual") > pl.col("line"))
        .then(1 - pl.col("chance"))
        .otherwise(pl.col("chance"))
    ).sort("surprise", descending=True)
    return Morning(
        total=_accuracy(rows),
        days={day: _accuracy(rows.filter(pl.col("day") == day)) for day in recent},
        markets={
            market: _accuracy(rows.filter(pl.col("market") == market))
            for market in sorted(rows["market"].unique())
        },
        bands=[Band(c, w, n) for c, w, n in bands.select("chance", "won", "len").iter_rows()],
        surprises=worst.head(5)
        .select("player", "market", "line", "chance", "expected", "actual")
        .to_dicts(),
        waiting=waiting,
    )
