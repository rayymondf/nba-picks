"""The track record: how logged picks did, with how far luck alone could move the numbers."""

from dataclasses import dataclass
from datetime import timedelta
from math import sqrt

import polars as pl

from nba_picks.odds.models import PLAYER_MARKETS, Market, Side
from nba_picks.storage.database import Connection
from nba_picks.tracking.log import HELD_BACK_BY, OLD_WAY, VERSION

NEEDED = 300  # players, each on one night: several bets on one player win or lose together
NEEDED_NIGHTS = 14
FIVES_ARE_KNOWN = timedelta(minutes=30)  # before tip-off
FEWEST_GAMES = 5  # to say anything about luck
GAME_LINES = [market.value for market in Market if market not in PLAYER_MARKETS]
# Sides that gain when the closing line is higher than the line taken.
GAINS_FROM_HIGHER = [Side.OVER.value]


@dataclass(frozen=True)
class Record:
    """Flat stakes of one unit. `error` values are one standard error."""

    picks: int
    tests: int  # settled players, each counted once a night however many bets there were
    nights: int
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
    def enough(self) -> bool:
        return self.tests >= NEEDED and self.nights >= NEEDED_NIGHTS

    @property
    def verdict(self) -> str:
        """The exit test of phase 4: enough picks, and better than the closing price."""
        if not self.enough:
            return (
                f"too early to tell: {self.tests} of {NEEDED} players "
                f"and {self.nights} of {NEEDED_NIGHTS} nights"
            )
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
               "closing_price", "closing_chance", "score"]  # fmt: skip
    words = ["day", "made_at", "commence_time", "book", "market", "side", "result"]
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


def best_of_each(picks: pl.DataFrame) -> pl.DataFrame:
    """For someone who takes one bet on a player: the one with the highest score."""
    return (
        distinct(picks)
        .sort("score", "value", descending=True)
        .unique(["day", "game_id", "player_id"], keep="first", maintain_order=True)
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
    roi, roi_error = _mean(settled, "profit")
    value, value_error = _mean(rows, "closing_value")
    return Record(
        picks=len(rows),
        tests=settled.n_unique(["day", "game_id", "player_id"]) if len(settled) else 0,
        nights=settled["day"].n_unique(),
        waiting=int(rows["result"].is_null().sum()),
        settled=len(settled),
        won=int((settled["result"] == "won").sum()),
        ties_and_voids=int(rows["result"].is_in(["tie", "void"]).sum()),
        expected_wins=float(settled["chance"].sum()),
        profit=float(settled["profit"].sum()),
        roi=roi,
        roi_error=roi_error,
        beat_close=_mean(rows, "better")[0],
        closed=int(rows["closing_price"].is_not_null().sum()),
        closing_value=value,
        closing_value_error=value_error,
    )


def _mean(rows: pl.DataFrame, column: str) -> tuple[float | None, float | None]:
    """The average, and how far luck alone could move it.

    Bets on one game share its pace, its score and its injuries. So luck is measured between
    games, and a hundred bets on one game say little more than a few.
    """
    known = rows.filter(pl.col(column).is_not_null())
    if known.is_empty():
        return None, None
    mean = float(known[column].sum()) / len(known)
    games = known.group_by("game_id").agg((pl.col(column) - mean).sum().alias("off"))["off"]
    if len(games) < FEWEST_GAMES:
        return mean, None
    spread = float((games**2).sum()) * len(games) / (len(games) - 1)
    return mean, sqrt(spread) / len(known)


def _picked(connection: Connection, day: str | None = None) -> pl.DataFrame:
    """Every recommended bet, of one day or of all, each once.

    All versions of the model are shown: this is a list to look through, not a test. When the app
    was updated during the day, each game shows the picks of the version that was last in use.
    """
    cursor = connection.execute(
        "SELECT version, day, game_id, market, player_id, made_at, book, label, side, line, price, "
        "chance, score, grade, result, actual FROM picks "
        "WHERE recommended AND day = coalesce(?, day) ORDER BY id",
        [day],
    )
    names = [column[0] for column in cursor.description]
    picks = pl.DataFrame(cursor.fetchall(), schema=names, orient="row", infer_schema_length=None)
    last = pl.col("version").sort_by("made_at", maintain_order=True).last()
    return distinct(picks.filter(pl.col("version") == last.over("day", "game_id")))


def every_pick(connection: Connection, day: str) -> list[dict[str, object]]:
    """The picks of one day with their results, best first."""
    picks = _picked(connection, day).sort("score", "chance", descending=True)
    return picks.drop("day", "version").to_dicts()


def every_day(connection: Connection) -> list[dict[str, object]]:
    """What each day's picks came to, with one unit on each. Months and years add up from these."""
    result, price = pl.col("result"), pl.col("price")
    settled = result.is_in(["won", "lost"]).fill_null(False)
    paid = pl.when(result == "won").then(price - 1).when(result == "lost").then(-1.0).otherwise(0.0)
    days = _picked(connection).group_by("day").agg(
        picks=pl.len(),
        won=(result == "won").sum(),
        lost=(result == "lost").sum(),
        waiting=result.is_null().sum(),
        profit=paid.sum(),
        expected_wins=pl.col("chance").filter(settled).sum(),  # of the settled ones
        current=(pl.col("version") == VERSION).all(),
    )  # fmt: skip
    return days.sort("day").to_dicts()


def report(connection: Connection) -> dict[str, Record]:
    """Overall first, the old way to pick, then parts, each sportsbook, and what is held back."""
    picks = load(connection)
    recommended = picks.filter(pl.col("recommended") == 1)
    each = distinct(recommended)
    over, under = (pl.col("side") == side.value for side in (Side.OVER, Side.UNDER))
    tip, made = (
        pl.col(name).str.to_datetime(time_zone="UTC") for name in ("commence_time", "made_at")
    )
    late = tip - made <= FIVES_ARE_KNOWN
    records = {
        "All recommended picks": summarise(each),
        "The old way to pick": summarise(distinct(load(connection, OLD_WAY))),
        "Only the best bet on each player": summarise(best_of_each(recommended)),
        "Overs": summarise(each.filter(over)),
        "Unders": summarise(each.filter(under)),
        "Picked in the last half hour": summarise(each.filter(late)),
        "Picked earlier than that": summarise(each.filter(~late)),
    }
    for book in recommended["book"].unique().sort():
        records[book] = summarise(recommended.filter(pl.col("book") == book))
    held = picks.filter(pl.col("recommended") == 0)
    game_line = pl.col("market").is_in(GAME_LINES)
    parts = {"Other stats, held back": ~game_line, "Game lines, held back": game_line}
    for name, part in parts.items():
        if len(rows := held.filter(part)):
            records[name] = summarise(distinct(rows))
    return records


def rules_on_trial(connection: Connection) -> dict[str, Record]:
    """For each rule, the bets that it alone held back. A useful rule holds back worse bets."""
    versions = connection.execute(
        "SELECT version, count(*) FROM picks WHERE substr(version, 1, ?) = ? "
        "GROUP BY version ORDER BY count(*) DESC, version",
        [len(HELD_BACK_BY), HELD_BACK_BY],
    ).fetchall()
    return {
        version.removeprefix(HELD_BACK_BY): summarise(distinct(load(connection, version)))
        for version, _ in versions
    }
