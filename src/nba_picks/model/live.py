"""Update a pre-game prediction with what has happened so far in the game.

The numbers were measured on play-by-play of 5,367 games and 44,808 player games since 2022,
then tested on seasons they had not seen. See docs/EXPERIMENTS.md. They come down to this:
the score so far counts in full, the rest of the game goes about as we expected before it,
and big leads shrink a little. A hot start says almost nothing about the rest of a game.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from math import exp, sqrt

import numpy as np
from scipy.stats import norm

GAME = 48.0  # minutes
# Minutes of usual shooting rates that weigh as much as the minutes played tonight.
USUAL_MINUTES = 250.0


@dataclass(frozen=True)
class Outlook:
    """What we expect at the end of the game."""

    margin: float  # of the home team
    total: float
    home_wins: float  # the chance


def outlook(before: Outlook, home: int, away: int, left: float) -> Outlook:
    """`left` is the minutes left to play, overtime included once it has begun."""
    rest = min(left, GAME) / GAME
    margin, total = home - away, home + away
    ahead = total - (1 - rest) * before.total
    final = (
        margin
        + rest * (1.04 + 0.14 * (1 - rest)) * before.margin
        - rest * (0.24 + 0.44 * (1 - rest)) * margin
    )
    # A close game is likely to get late fouls and free throws, or overtime.
    close = (1 - rest) * (0.55 + 5.6 * exp(-((margin / 4) ** 2)))
    points = total + rest * (0.994 * before.total + 0.066 * ahead) + close
    spread = sqrt(3.2 + 250 * rest - 58 * rest**2)
    return Outlook(final, points, float(norm.cdf(final / spread)))


def minutes_to_come(
    expected: float, played: float, fouls: float, margin: float, left: float
) -> float:
    """How many more minutes a player gets."""
    rest = min(left, GAME) / GAME
    # Extra minutes so far carry over mostly around halftime.
    kept = float(np.interp(rest, [0, 0.25, 0.5, 0.75], [0, 0.09, 0.43, 0]))
    minutes = 0.965 * rest * expected + 0.6 * rest + kept * (played - (1 - rest) * expected)
    if rest <= 0.5:  # in a blowout the starters sit and the bench plays
        minutes -= 0.019 * max(0.0, abs(margin) - 10) * (expected - 24)
    minutes -= 1.4 * max(0.0, fouls - 4 * (1 - rest) - 1)  # in foul trouble
    return min(max(0.0, minutes), left)


def final_numbers(
    expected: Mapping[str, float], now: Mapping[str, float], margin: float, left: float
) -> dict[str, float]:
    """Each stat at the end of the game. Both need `minutes`, and `now` may hold `fouls`."""
    usual, played = max(expected["minutes"], 1.0), now.get("minutes", 0.0)
    more = minutes_to_come(usual, played, now.get("fouls", 0.0), margin, left)
    result = {"minutes": played + more}
    for stat, value in expected.items():
        if stat != "minutes":
            so_far = now.get(stat, 0.0)
            rate = (USUAL_MINUTES * value / usual + so_far) / (USUAL_MINUTES + played)
            result[stat] = so_far + 0.97 * more * rate
    return result
