"""How likely are several bets on the same game to win together?

Results in one game move together: a player who scores a lot has usually made threes. Each
bet's own chance comes from the model. These links, measured on past games, only say how the
chances combine. They are correlations between results after allowing for what the model
already expected. See docs/EXPERIMENTS.md.
"""

from collections.abc import Sequence
from itertools import combinations
from math import prod

import numpy as np
from scipy.special import ndtri
from scipy.stats import multivariate_normal

from nba_picks.odds.models import Market, Side
from nba_picks.rating.judge import STAT_OF, Bet

SAME_PLAYER = {
    ("fg3m", "pts"): 0.72, ("pts", "reb"): 0.28, ("ast", "reb"): 0.22, ("ast", "pts"): 0.16,
    ("fg3m", "reb"): 0.14, ("ast", "fg3m"): 0.11,
}  # fmt: skip
TEAMMATES = {
    ("pts", "pts"): -0.05, ("fg3m", "pts"): -0.04, ("ast", "fg3m"): 0.04, ("ast", "pts"): 0.03,
    ("ast", "ast"): -0.03, ("ast", "reb"): -0.02, ("reb", "reb"): -0.02,
    ("fg3m", "fg3m"): -0.01, ("fg3m", "reb"): -0.01, ("pts", "reb"): -0.01,
}  # fmt: skip
# With the margin of the player's own team, and with the points of both teams.
OWN_MARGIN = {"pts": 0.15, "fg3m": 0.12, "reb": 0.12, "ast": 0.10}
TOTAL = {"pts": 0.15, "fg3m": 0.13, "ast": 0.11, "reb": -0.06}
# Opponents, and the margin with the total, showed no link worth using.


def link(first: Bet, second: Bet, homes: dict[int, bool]) -> float:
    """The correlation between winning two bets on one game. `homes`: who plays at home."""
    toward = 1.0
    for bet in (first, second):
        toward *= 1 if bet.side in (Side.OVER, Side.HOME) else -1
    stats = [STAT_OF[bet.market] for bet in (first, second) if bet.market in STAT_OF]
    if len(stats) == 2:
        pair = (min(stats), max(stats))
        if first.player_id == second.player_id:
            if stats[0] == stats[1]:
                raise ValueError("two of these bets are on the same stat of the same player")
            return toward * SAME_PLAYER[pair]
        same_team = homes[first.player_id or 0] == homes[second.player_id or 0]
        return toward * TEAMMATES[pair] if same_team else 0.0
    if not stats:
        if (first.market is Market.TOTAL) == (second.market is Market.TOTAL):
            raise ValueError("two of these bets are on the same result")
        return 0.0
    player, game = (first, second) if first.market in STAT_OF else (second, first)
    if game.market is Market.TOTAL:
        return toward * TOTAL[stats[0]]
    return toward * OWN_MARGIN[stats[0]] * (1 if homes[player.player_id or 0] else -1)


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
        together = multivariate_normal.cdf(limits, cov=links, rng=np.random.default_rng(0))
        result *= min(max(float(together), 0.0), *own)
    return result
