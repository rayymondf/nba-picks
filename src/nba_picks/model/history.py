"""What was known before each game: averages that lean toward recent games."""

import numpy as np
from numpy.typing import NDArray

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]


def past_sums(
    group: Ints, day: Ints, season: Ints, values: Floats, half_life: float, carry: float
) -> Floats:
    """For each row, the sum of `values` over the group's earlier days, recent ones counting more.

    A game counts half as much after `half_life` further games by the same group. When a
    new season starts, everything before it is multiplied by `carry`. Rows of the same day
    never see each other. `values` has one column per quantity.
    """
    decay = 0.5 ** (1 / half_life)
    order = np.lexsort((day, group))
    result = np.zeros_like(values)
    total = np.zeros(values.shape[1])
    today = np.zeros(values.shape[1])
    last_group, last_day, last_season = -1, -1, -1
    for row in order:
        if group[row] != last_group:
            total, today = np.zeros_like(total), np.zeros_like(total)
        elif day[row] != last_day:
            total = (total + today) * decay
            today = np.zeros_like(total)
            if season[row] != last_season:
                total = total * carry
        result[row] = total
        today = today + values[row]
        last_group, last_day, last_season = group[row], day[row], season[row]
    return result


def shrink(total: Floats, weight: Floats, prior: Floats | float, strength: float) -> Floats:
    """A weighted average, pulled toward `prior` as if it had `strength` extra weight."""
    average: Floats = (total + strength * np.asarray(prior)) / (weight + strength)
    return average
