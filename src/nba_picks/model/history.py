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
    if len(values) == 0:
        return np.zeros_like(values)
    decay = 0.5 ** (1 / half_life)
    order = np.lexsort((day, group))
    groups, days, seasons = group[order], day[order], season[order]
    # A visit is one group on one day. All rows of a visit get the same answer.
    new_group = np.concatenate([[True], groups[1:] != groups[:-1]])
    starts = np.flatnonzero(new_group | np.concatenate([[True], days[1:] != days[:-1]]))
    added = np.add.reduceat(values[order], starts, axis=0)
    fade = np.full((len(starts), 1), decay)
    fade[1:][seasons[starts[1:]] != seasons[starts[:-1]]] *= carry

    # Each visit follows from the group's visit before it, so take the second visit of every
    # group at once, then the third, and so on. That is a hundred times fewer steps.
    firsts = np.flatnonzero(new_group[starts])
    lengths = np.diff(np.append(firsts, len(starts)))
    turn = np.arange(len(starts)) - np.repeat(firsts, lengths)
    by_turn = np.argsort(turn, kind="stable")
    total = np.zeros_like(added)
    for visits in np.split(by_turn, np.cumsum(np.bincount(turn)))[1:-1]:
        total[visits] = (total[visits - 1] + added[visits - 1]) * fade[visits]

    result = np.empty_like(values)
    result[order] = np.repeat(total, np.diff(np.append(starts, len(values))), axis=0)
    return result


def shrink(total: Floats, weight: Floats, prior: Floats | float, strength: float) -> Floats:
    """A weighted average, pulled toward `prior` as if it had `strength` extra weight."""
    average: Floats = (total + strength * np.asarray(prior)) / (weight + strength)
    return average
