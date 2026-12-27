"""How likely are several bets on the same game to win together?

Results in one game move together: a player who scores a lot has usually made threes. Each
bet's own chance comes from the model. These links, measured on past games, only say how the
chances combine. They are correlations between results after allowing for what the model
already expected. See docs/EXPERIMENTS.md.
"""

from collections.abc import Sequence
from itertools import combinations
from math import hypot, prod, sqrt

import numpy as np
from scipy.special import ndtri
from scipy.stats import multivariate_normal

from nba_picks.model.features import COMBOS, DOUBLES
from nba_picks.odds.models import Market, Side
from nba_picks.rating.judge import STAT_OF, Bet

SAME_PLAYER = {
    ("fg3m", "pts"): 0.72, ("pts", "reb"): 0.28, ("ast", "reb"): 0.22, ("ast", "pts"): 0.16,
    ("fg3m", "reb"): 0.14, ("ast", "fg3m"): 0.11,
    ("pts", "stl"): 0.16, ("reb", "stl"): 0.10, ("ast", "stl"): 0.13, ("fg3m", "stl"): 0.07,
    ("blk", "pts"): 0.09, ("blk", "reb"): 0.12, ("ast", "blk"): 0.06, ("blk", "fg3m"): 0.04,
    ("pts", "tov"): 0.13, ("reb", "tov"): 0.14, ("ast", "tov"): 0.10, ("fg3m", "tov"): 0.06,
    ("blk", "stl"): 0.04, ("stl", "tov"): 0.08, ("blk", "tov"): 0.03,
}  # fmt: skip
# Teammates' steals, blocks and turnovers showed no link worth using.
TEAMMATES = {
    ("pts", "pts"): -0.05, ("fg3m", "pts"): -0.04, ("ast", "fg3m"): 0.04, ("ast", "pts"): 0.03,
    ("ast", "ast"): -0.03, ("ast", "reb"): -0.02, ("reb", "reb"): -0.02,
    ("fg3m", "fg3m"): -0.01, ("fg3m", "reb"): -0.01, ("pts", "reb"): -0.01,
}  # fmt: skip
# With the margin of the player's own team, and with the points of both teams.
OWN_MARGIN = {
    "pts": 0.15, "fg3m": 0.12, "reb": 0.12, "ast": 0.10, "stl": 0.06, "blk": 0.04, "tov": -0.08,
}  # fmt: skip
TOTAL = {"pts": 0.15, "fg3m": 0.13, "ast": 0.11, "reb": -0.06, "tov": -0.04}
# How far each stat typically strays from its forecast, to link bets on several stats at once.
STRAY = {
    "pts": 6.2, "reb": 2.6, "ast": 1.9, "fg3m": 1.2, "stl": 1.0, "blk": 0.8, "tov": 1.2,
}  # fmt: skip
# Opponents, and the margin with the total, showed no link worth using.

# Each game line as so much home margin and so much total, in points of usual miss.
MARGIN_MISS, TOTAL_MISS = 13.5, 18.5
GAME_LINES = {
    Market.MONEYLINE: (1, 0), Market.SPREAD: (1, 0), Market.TOTAL: (0, 1),
    Market.HOME_TOTAL: (1, 1), Market.AWAY_TOTAL: (-1, 1),
}  # fmt: skip


def _parts(market: Market) -> tuple[str, ...]:
    stat = STAT_OF[market]
    # A double-double is about these three together.
    return ("pts", "reb", "ast") if stat in DOUBLES else COMBOS.get(stat, (stat,))


def _direction(market: Market) -> tuple[float, float]:
    margin, total = (
        part * miss
        for part, miss in zip(GAME_LINES[market], (MARGIN_MISS, TOTAL_MISS), strict=True)
    )
    length = hypot(margin, total)
    return margin / length, total / length


def _shared(
    first: tuple[str, ...], second: tuple[str, ...], links: dict[tuple[str, str], float],
    own: float | None,
) -> float:  # fmt: skip
    """The covariance of two sums of stats. `own` is the link of a stat with itself."""
    total = 0.0
    for a in first:
        for b in second:
            tie = own if a == b and own is not None else links.get((min(a, b), max(a, b)), 0.0)
            total += tie * STRAY[a] * STRAY[b]
    return total


def _spread(parts: tuple[str, ...]) -> float:
    return sqrt(_shared(parts, parts, SAME_PLAYER, own=1.0))


def _with_game(parts: tuple[str, ...], links: dict[str, float]) -> float:
    return sum(links.get(part, 0.0) * STRAY[part] for part in parts) / _spread(parts)


def link(first: Bet, second: Bet, homes: dict[int, bool]) -> float:
    """The correlation between winning two bets on one game. `homes`: who plays at home."""
    toward = 1.0
    for bet in (first, second):
        toward *= 1 if bet.side in (Side.OVER, Side.HOME) else -1
    stats = [_parts(bet.market) for bet in (first, second) if bet.market in STAT_OF]
    if len(stats) == 2:
        spread = _spread(stats[0]) * _spread(stats[1])
        if first.player_id == second.player_id:
            if {STAT_OF[first.market], STAT_OF[second.market]} & set(DOUBLES):
                raise ValueError(
                    "a double-double cannot be rated together with another bet on the same player"
                )
            if stats[0] == stats[1]:
                raise ValueError("two of these bets are on the same stat of the same player")
            return toward * _shared(stats[0], stats[1], SAME_PLAYER, own=1.0) / spread
        if homes[first.player_id or 0] != homes[second.player_id or 0]:
            return 0.0
        return toward * _shared(stats[0], stats[1], TEAMMATES, own=None) / spread
    if not stats:
        a, b = _direction(first.market), _direction(second.market)
        if a == b:
            raise ValueError("two of these bets are on the same result")
        return toward * (a[0] * b[0] + a[1] * b[1])
    player, game = (first, second) if first.market in STAT_OF else (second, first)
    margin, total = _direction(game.market)
    at_home = 1 if homes[player.player_id or 0] else -1
    return toward * (
        margin * at_home * _with_game(stats[0], OWN_MARGIN) + total * _with_game(stats[0], TOTAL)
    )


def chance_together(bets: Sequence[Bet], chances: Sequence[float], homes: dict[int, bool]) -> float:
    """The chance that every bet wins. Bets on different games do not affect each other."""
    games: dict[int, list[int]] = {}
    for at, bet in enumerate(bets):
        games.setdefault(bet.game_id, []).append(at)
    result = 1.0
    for legs in games.values():
        links = np.eye(len(legs))
        for a, b in combinations(range(len(legs)), 2):
            links[a, b] = links[b, a] = link(bets[legs[a]], bets[legs[b]], homes)
        own = [chances[at] for at in legs]
        if len(legs) == 1 or np.allclose(links, np.eye(len(legs))) or min(own) <= 0:
            result *= prod(own)
            continue
        limits = ndtri(np.clip(own, 1e-9, 1 - 1e-9))
        together = multivariate_normal.cdf(
            # Points, rebounds, and points + rebounds together leave nothing free: "singular".
            limits, cov=links, allow_singular=True, rng=np.random.default_rng(0),
        )  # fmt: skip
        result *= min(max(float(together), 0.0), *own)
    return result
