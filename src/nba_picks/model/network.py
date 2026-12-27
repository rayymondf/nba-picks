"""A small neural network that forecasts minutes and every main stat at once.

It is wrong about different games than the trees are, so a mix of both beats either one.
Written in NumPy, because a deep learning library would be bigger than the rest of the app.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from nba_picks.model.history import Floats

type Singles = NDArray[np.float32]  # half the memory and twice as fast

NETWORKS = 4  # they start from different random numbers, and their forecasts are averaged
HIDDEN = (256, 64)
EPOCHS = 6
BATCH = 1024
RATE = 2e-3
DECAY = 0.2  # pulls every weight towards zero
DROPPED = 0.2  # share of cells switched off at random, so none is relied on too much
MINUTES = 6.0  # minutes are learned in steps of this size, to be on the scale of the stats
WARM_UP = 50


@dataclass(frozen=True)
class Layers:
    weights: list[Singles]
    bias: list[Singles]

    def outputs(self, z: Singles) -> Singles:
        for weights, bias in zip(self.weights[:-1], self.bias[:-1], strict=True):
            z = np.maximum(z @ weights + bias, 0)
        result: Singles = z @ self.weights[-1] + self.bias[-1]
        return result


@dataclass(frozen=True)
class Network:
    center: Floats
    scale: Floats
    stats: list[str]
    layers: list[Layers]

    def corrections(self, x: Floats) -> tuple[Floats, dict[str, Floats]]:
        """Minutes to add to the usual ones, and what to multiply each starting point by."""
        each = [layers.outputs(_scaled(x, self.center, self.scale)) for layers in self.layers]
        minutes = np.mean([outputs[:, 0] for outputs in each], axis=0) * MINUTES
        factors = np.mean([np.exp(np.clip(outputs[:, 1:], -2, 2)) for outputs in each], axis=0)
        return minutes.astype(float), {
            stat: factors[:, column].astype(float) for column, stat in enumerate(self.stats)
        }


def _scaled(x: Floats, center: Floats, scale: Floats) -> Singles:
    return np.clip((x - center) / scale, -4, 4).astype(np.float32)


def fit_network(
    x: Floats,
    extra_minutes: Floats,
    results: dict[str, tuple[Floats, Floats]],
    weights: Floats,
) -> Network:
    """`results` holds what happened and the starting point for each stat."""
    center, scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-6)
    z = _scaled(x, center, scale)
    actual, start = (
        np.column_stack([pair[side] for pair in results.values()]).astype(np.float32)
        for side in (0, 1)
    )
    minutes = (extra_minutes / MINUTES).astype(np.float32)
    share = (weights / weights.mean()).astype(np.float32)
    layers = [_fit_one(z, minutes, actual, start, share, seed) for seed in range(NETWORKS)]
    return Network(center, scale, list(results), layers)


def _fit_one(
    z: Singles, minutes: Singles, actual: Singles, start: Singles, share: Singles, seed: int
) -> Layers:
    """Adam with weight decay. Squared misses for minutes and Poisson for the stats."""
    random = np.random.default_rng(seed)
    sizes = (z.shape[1], *HIDDEN, 1 + actual.shape[1])
    weights = [
        (random.normal(size=pair) * np.sqrt(2 / pair[0])).astype(np.float32)
        for pair in zip(sizes, sizes[1:], strict=False)
    ]
    weights[-1] *= 0.01  # start from the player's usual numbers
    bias = [np.zeros(size, np.float32) for size in sizes[1:]]
    values = [*weights, *bias]
    slope = [np.zeros_like(value) for value in values]
    square = [np.zeros_like(value) for value in values]
    size = 1 / np.maximum(actual.mean(axis=0), 0.5)  # so that points do not drown the rest
    batch = min(BATCH, len(z))
    steps, step = EPOCHS * (len(z) // batch), 0
    for _ in range(EPOCHS):
        order = random.permutation(len(z))
        for first in range(0, len(z) - batch + 1, batch):
            rows = order[first : first + batch]
            layer = z[rows] * (random.random((batch, z.shape[1])) > DROPPED / 2)
            inputs, open_cells = [layer], []
            for w, b in zip(weights[:-1], bias[:-1], strict=True):
                raw = layer @ w + b
                kept = (raw > 0) * (random.random(raw.shape) > DROPPED) / np.float32(1 - DROPPED)
                layer = (raw * kept).astype(np.float32)
                inputs.append(layer)
                open_cells.append(kept)
            outputs = layer @ weights[-1] + bias[-1]
            wrong = np.empty_like(outputs)
            wrong[:, 0] = (outputs[:, 0] - minutes[rows]) * MINUTES**2 / 40
            expected = start[rows] * np.exp(np.clip(outputs[:, 1:], -2, 2))
            wrong[:, 1:] = (expected - actual[rows]) * size
            wrong *= share[rows, None] / batch

            changes = [np.zeros(0, np.float32)] * len(values)
            for at in reversed(range(len(weights))):
                changes[at] = inputs[at].T @ wrong
                changes[len(weights) + at] = wrong.sum(axis=0)
                if at:
                    wrong = ((wrong @ weights[at].T) * open_cells[at - 1]).astype(np.float32)
            step += 1
            rate = RATE / 2 * (1 + np.cos(np.pi * step / steps)) * min(1, step / WARM_UP)
            for at, (value, change) in enumerate(zip(values, changes, strict=True)):
                slope[at] += 0.1 * (change - slope[at])
                square[at] += 0.001 * (change**2 - square[at])
                spread = np.sqrt(square[at] / (1 - 0.999**step)) + 1e-8
                value -= (rate * slope[at] / (1 - 0.9**step) / spread).astype(np.float32)
                if at < len(weights):
                    value *= np.float32(1 - rate * DECAY)
    return Layers(weights, bias)
