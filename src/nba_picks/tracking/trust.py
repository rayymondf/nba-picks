"""Learn from graded forecasts how much of our disagreement with the sportsbooks is right.

If the books say 50% and we say 60%, a share of 0.39 means such bets come in about 54% of the
time. The share only decides which picks are held back and how big a stake is. It never
changes our own chance or the score.

Every graded player line counts, not only the picks, so there are hundreds of new results a
day. The start is what 6,881 past lines showed, and it takes many results to move it.
"""

from dataclasses import dataclass

import numpy as np
import polars as pl
from scipy.special import expit, logit

from nba_picks.model.history import Floats
from nba_picks.odds.models import Market
from nba_picks.rating.score import TRUST
from nba_picks.storage.database import Connection

# How sure the past lines were of the share, in standard errors of 0.09, see docs/MODEL.md.
START_ERROR = 0.09
# How different the stats are expected to be from each other.
STAT_ERROR = 0.15


@dataclass(frozen=True)
class Share:
    share: float
    error: float  # one standard error
    lines: int


def learn(connection: Connection) -> dict[Market | None, Share]:
    """One share for each stat with results. `None` stands for all stats together."""
    cursor = connection.execute(
        "SELECT market, game_id, chance, market_chance, actual > line AS won FROM forecasts "
        "WHERE actual IS NOT NULL AND actual != line AND market_chance IS NOT NULL"
    )
    rows = pl.DataFrame(
        cursor.fetchall(),
        schema={
            "market": pl.String, "game_id": pl.Int64, "ours": pl.Float64, "theirs": pl.Float64,
            "won": pl.Int64,
        },
        orient="row",
    )  # fmt: skip
    overall = _fit(rows, TRUST, START_ERROR)
    result: dict[Market | None, Share] = {None: overall}
    for (market,), each in rows.group_by("market"):
        result[Market(market)] = _fit(each, overall.share, STAT_ERROR)
    return result


def _fit(rows: pl.DataFrame, start: float, start_error: float) -> Share:
    """The share that explains the results best, held back towards `start`."""
    if rows.is_empty():
        return Share(start, start_error, 0)
    ours, theirs = (
        logit(np.clip(rows[name].to_numpy(), 0.001, 0.999)) for name in ("ours", "theirs")
    )
    apart, won = ours - theirs, rows["won"].to_numpy().astype(float)
    share, held = start, 1 / start_error**2

    def slopes(share: float) -> tuple[Floats, float]:
        chance = expit(theirs + share * apart)
        return apart * (won - chance), float((apart**2 * chance * (1 - chance)).sum())

    # Lines in one game win and lose together, so they prove less than their number suggests.
    each, information = slopes(share)
    games = rows.select("game_id", each=pl.Series(each - each.mean()))
    shared = games.group_by("game_id").agg(pl.col("each").sum())["each"].to_numpy()
    crowding = max(1.0, float((shared**2).sum()) / information) if information else 1.0
    for _ in range(20):
        each, information = slopes(share)
        total = information / crowding + held
        share += (float(each.sum()) / crowding - held * (share - start)) / total
    return Share(min(1.0, max(0.0, share)), total**-0.5, len(rows))


def shares(connection: Connection) -> dict[Market | None, float]:
    return {market: each.share for market, each in learn(connection).items()}
