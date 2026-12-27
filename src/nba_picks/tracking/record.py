"""The track record: how logged picks did, with how far luck alone could move the numbers."""

from dataclasses import dataclass
from math import sqrt

import polars as pl

from nba_picks.odds.models import PLAYER_MARKETS, Market, Side
from nba_picks.storage.database import Connection
from nba_picks.tracking.log import VERSION

NEEDED = 300
GAME_LINES = [market.value for market in Market if market not in PLAYER_MARKETS]
# Sides that gain when the closing line is higher than the line taken.
GAINS_FROM_HIGHER = [Side.OVER.value]


@dataclass(frozen=True)
class Record:
    """Flat stakes of one unit. `error` values are one standard error."""

    picks: int
    waiting: int
    settled: int  # won or lost
    won: int
    ties_and_voids: int
    expected_wins: float  # what the model's chances add up to
    profit: float  # units
    roi: float | None
    roi_error: float | None
    beat_close: float | None  # share of picks taken at a better line or price than the close
    closed: int  # picks with a known closing price
    closing_value: float | None  # average return if the closing price is the true chance
    closing_value_error: float | None

    @property
    def verdict(self) -> str:
        """The exit test of phase 4: enough picks, and better than the closing price."""
        if self.settled < NEEDED:
            return f"too early to tell: {self.settled} of {NEEDED} picks settled"
        if self.closing_value is None or self.closing_value_error is None:
            return "no closing prices to compare with"
        if self.closing_value > 2 * self.closing_value_error:
            return "beats the closing price"
        return "does not beat the closing price, so do not bet on it"


def load(connection: Connection, version: str = VERSION) -> pl.DataFrame:
    cursor = connection.execute("SELECT * FROM picks WHERE version = ? ORDER BY id", [version])
    names = [column[0] for column in cursor.description]
    picks = pl.DataFrame(cursor.fetchall(), schema=names, orient="row", infer_schema_length=None)
    # A column with nothing in it yet still needs its type.
    numbers = ["line", "price", "chance", "value", "actual", "market_chance", "closing_line",
               "closing_price", "closing_chance"]  # fmt: skip
    words = ["day", "made_at", "book", "market", "side", "result"]
    return picks.with_columns(
        pl.col(numbers).cast(pl.Float64), pl.col(words).cast(pl.String),
        pl.col("recommended").cast(pl.Int64),
    )  # fmt: skip


def distinct(picks: pl.DataFrame) -> pl.DataFrame:
    """One row per bet. The same bet at five books is one result, not five."""
    key = ["day", "game_id", "market", "player_id"]
    return picks.sort("made_at", "price", descending=[False, True]).unique(
        key, keep="first", maintain_order=True
    )


def summarise(picks: pl.DataFrame) -> Record:
    result = pl.col("result")
    profit = (
        pl.when(result == "won").then(pl.col("price") - 1).when(result == "lost").then(-1.0)
    )  # fmt: skip
    # Lines move as well as prices, and a line that moved our way is a win over the close.
    moved = pl.col("closing_line") - pl.col("line")
    gain = pl.when(pl.col("side").is_in(GAINS_FROM_HIGHER)).then(moved).otherwise(-moved)
    better = (
        pl.when(pl.col("closing_price").is_null())
        .then(None)
        .when(gain.fill_null(0) != 0)
        .then(gain > 0)
        .when(pl.col("price") != pl.col("closing_price"))
        .then(pl.col("price") > pl.col("closing_price"))
    )
    same = pl.col("closing_line").eq_missing(pl.col("line"))
    rows = picks.with_columns(
        profit=profit,
        better=better.cast(pl.Float64),
        closing_value=pl.when(same).then(pl.col("closing_chance") * pl.col("price") - 1),
    )
    settled = rows.filter(result.is_in(["won", "lost"]))
    roi, roi_error = _mean(settled["profit"])
    value, value_error = _mean(rows["closing_value"])
    return Record(
        picks=len(rows),
        waiting=int(rows["result"].is_null().sum()),
        settled=len(settled),
        won=int((settled["result"] == "won").sum()),
        ties_and_voids=int(rows["result"].is_in(["tie", "void"]).sum()),
        expected_wins=float(settled["chance"].sum()),
        profit=float(settled["profit"].sum()),
        roi=roi,
        roi_error=roi_error,
        beat_close=_mean(rows["better"])[0],
        closed=int(rows["closing_price"].is_not_null().sum()),
        closing_value=value,
        closing_value_error=value_error,
    )


def _mean(values: pl.Series) -> tuple[float | None, float | None]:
    values = values.drop_nulls().cast(pl.Float64)
    if values.is_empty():
        return None, None
    mean = float(values.sum()) / len(values)
    if len(values) < 2:
        return mean, None
    spread = float(((values - mean) ** 2).sum()) / (len(values) - 1)
    return mean, sqrt(spread / len(values))


def report(connection: Connection) -> dict[str, Record]:
    """Overall first, then each sportsbook, then the game lines that are held back."""
    picks = load(connection)
    recommended = picks.filter(pl.col("recommended") == 1)
    records = {"All recommended picks": summarise(distinct(recommended))}
    for book in recommended["book"].unique().sort():
        records[book] = summarise(recommended.filter(pl.col("book") == book))
    held = picks.filter(pl.col("recommended") == 0)
    if len(held):
        records["Game lines, not recommended"] = summarise(distinct(held))
    return records
