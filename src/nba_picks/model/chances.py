"""Turn expected minutes and stats into a chance for any line."""

from dataclasses import dataclass

import numpy as np
from scipy.special import betainc, ndtr

from nba_picks.model.history import Floats

# Playing time is described by 20 equally likely outcomes for each kind of player.
OUTCOMES = 20
ROLES = np.array([20.0, 26.0, 32.0])  # expected minutes where one kind ends


@dataclass(frozen=True)
class PlayingTime:
    """How actual minutes compare with expected ones: foul trouble, blowouts, injuries."""

    ratios: Floats  # one row per role, one column per outcome

    def outcomes(self, expected_minutes: Floats) -> Floats:
        result: Floats = self.ratios[np.digitize(expected_minutes, ROLES)]
        return result


def fit_playing_time(actual: Floats, expected: Floats) -> PlayingTime:
    ratio, role = actual / expected, np.digitize(expected, ROLES)
    steps = (np.arange(OUTCOMES) + 0.5) / OUTCOMES
    groups = [ratio[role == r] for r in range(len(ROLES) + 1)]
    ratios = np.stack([np.quantile(g if len(g) >= 200 else ratio, steps) for g in groups])
    return PlayingTime(ratios / ratios.mean(axis=1, keepdims=True))


@dataclass(frozen=True)
class Spread:
    """How far results fall from the expected value: variance = a * mean + b * mean ** 2."""

    linear: float
    square: float
    # Points come from many baskets, so they are spread more evenly around the expected value
    # than rare events are. This share of the chance follows a bell curve. See
    # docs/EXPERIMENTS.md, "Why the app liked unders".
    bell: float = 0.0

    def variance(self, mean: Floats) -> Floats:
        # A count cannot be less spread out than this without a different distribution.
        result: Floats = np.maximum(self.linear * mean + self.square * mean**2, 1.02 * mean)
        return result


def fit_spread(
    actual: Floats,
    mean: Floats,
    weights: Floats,
    playing_time: Floats | None = None,
    bell: float = 0.0,
) -> Spread:
    """Least squares on squared misses, scaled so that big scorers do not dominate.

    With `playing_time`, only the misses that minutes do not explain are left to fit.
    """
    means = mean[:, None] * (np.ones((1, 1)) if playing_time is None else playing_time)
    scale = weights / np.maximum(mean, 0.3) ** 2
    design = np.column_stack([means.mean(axis=1), (means**2).mean(axis=1)])
    left = (design * scale[:, None]).T @ design
    right = (design * scale[:, None]).T @ ((actual - mean) ** 2 - means.var(axis=1))
    linear, square = np.linalg.solve(left, right)
    return Spread(float(linear), float(square), bell)


def chance_over(
    line: Floats, mean: Floats, spread: Spread, playing_time: Floats | None = None
) -> Floats:
    """The chance of finishing above `line`. On a whole-number line, a tie is not a win.

    With `playing_time`, the chance is averaged over the ways the minutes could turn out.
    Otherwise `spread` must already include the effect of minutes.
    """
    result: Floats = _chances(line, mean, spread, playing_time).mean(axis=1)
    return result


def _chances(line: Floats, mean: Floats, spread: Spread, playing_time: Floats | None) -> Floats:
    """One column for each way the minutes could turn out."""
    needed = np.floor(line)[:, None] + 1
    means = mean[:, None] * (np.ones((1, 1)) if playing_time is None else playing_time)
    means = np.maximum(means, 0.01)
    # The upper tail of a negative binomial distribution.
    variance = spread.variance(means)
    size = means**2 / (variance - means)
    tail = betainc(np.maximum(needed, 1), size, means / (size + means))
    if spread.bell:
        bell = ndtr((means - needed + 0.5) / np.sqrt(variance))
        tail = (1 - spread.bell) * tail + spread.bell * bell
    result: Floats = np.where(needed <= 0, 1.0, tail)
    return result


def chance_of_tens(
    means: list[Floats], spreads: list[Spread], playing_time: Floats
) -> dict[int, Floats]:
    """The chance of ten or more in at least two, and in all three, of three stats.

    Extra minutes help all three at once. For given minutes they are taken as independent,
    which past games bear out: see docs/EXPERIMENTS.md.
    """
    line = np.full(len(means[0]), 9.5)
    a, b, c = (
        _chances(line, mean, spread, playing_time)
        for mean, spread in zip(means, spreads, strict=True)
    )
    every = a * b * c
    return {
        2: (a * b + a * c + b * c - 2 * every).mean(axis=1),
        3: every.mean(axis=1),
    }
