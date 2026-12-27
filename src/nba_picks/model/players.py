"""Predict a player's minutes and stats."""

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import polars as pl

from nba_picks.model.chances import PlayingTime, Spread, chance_over, fit_playing_time, fit_spread
from nba_picks.model.features import COMBOS, STATS
from nba_picks.model.history import Floats
from nba_picks.model.recipe import Recipe

# What every set of trees shares. The rest comes from the recipe.
SETTINGS = {
    "max_bin": 63,
    "bagging_fraction": 0.7,
    "bagging_freq": 1,
    "verbosity": -1,
    "deterministic": True,
    "force_row_wise": True,
}
FIRST_SEED = 7
# Games by newcomers are too unusual to learn from.
MIN_GAMES = 5
SIMPLE_RIDGE = 300.0


@dataclass(frozen=True)
class Simple:
    """A Poisson regression: straight-line effects only, so it errs differently."""

    center: Floats
    scale: Floats
    slopes: Floats

    def correction(self, x: Floats) -> Floats:
        """What to multiply the starting point by."""
        z = np.clip((x - self.center) / self.scale, -4, 4)
        result: Floats = np.exp(np.clip(self.slopes[0] + z @ self.slopes[1:], -2, 2))
        return result


def fit_simple(x: Floats, actual: Floats, start: Floats, weights: Floats) -> Simple:
    center, scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-6)
    z = np.column_stack([np.ones(len(x)), np.clip((x - center) / scale, -4, 4)])
    slopes = np.zeros(z.shape[1])
    penalty = SIMPLE_RIDGE * np.eye(len(slopes))
    penalty[0, 0] = 0
    for _ in range(6):
        mean = start * np.exp(np.clip(z @ slopes, -2, 2))
        gradient = z.T @ (weights * (actual - mean)) - penalty @ slopes
        curvature = (z * (weights * mean)[:, None]).T @ z + penalty
        slopes = slopes + np.linalg.solve(curvature, gradient)
    return Simple(center, scale, slopes)


@dataclass(frozen=True)
class PlayerModel:
    features: list[str]
    minutes: list[lgb.Booster]
    stats: dict[str, list[lgb.Booster]]
    simple: dict[str, Simple]
    simple_share: float
    spreads: dict[str, Spread]
    playing_time: PlayingTime
    typical: dict[str, float]  # the average of each feature in the training games

    def predict(self, rows: pl.DataFrame) -> dict[str, Floats]:
        """Expected minutes and expected value of each stat, if the player plays."""
        x = rows.select(self.features).to_numpy()
        usual = rows["x_minutes_in_role"].to_numpy()
        expected = {"minutes": np.clip(usual + _raw(self.minutes, x), 1, 46)}
        for stat, boosters in self.stats.items():
            correction = _blend(boosters, self.simple[stat], self.simple_share, x)
            expected[stat] = starting_point(rows, stat) * correction
        for name, parts in COMBOS.items():
            expected[name] = np.sum([expected[part] for part in parts], axis=0)
        return expected

    def chance_over(self, stat: str, line: Floats, expected: dict[str, Floats]) -> Floats:
        """`expected` is what `predict` returned for the same rows."""
        playing_time = self.playing_time.outcomes(expected["minutes"])
        return chance_over(line, expected[stat], self.spreads[stat], playing_time)


def _raw(boosters: list[lgb.Booster], x: Floats) -> Floats:
    """The average of several sets of trees, whose mistakes partly cancel out."""
    each = [np.asarray(booster.predict(x, raw_score=True), dtype=float) for booster in boosters]
    result: Floats = np.mean(each, axis=0)
    return result


def _blend(boosters: list[lgb.Booster], simple: Simple, share: float, x: Floats) -> Floats:
    trees: Floats = np.exp(_raw(boosters, x))
    return (1 - share) * trees + share * simple.correction(x)


def starting_point(rows: pl.DataFrame, stat: str) -> Floats:
    """The player's usual rate over his usual minutes. The model learns corrections to it."""
    product = rows[f"x_{stat}_rate"] * rows["x_minutes_in_role"]
    result: Floats = np.maximum(product.to_numpy(), 0.02)
    return result


def feature_names(rows: pl.DataFrame) -> list[str]:
    return [name for name in rows.columns if name.startswith("x_")]


def recency_weights(rows: pl.DataFrame, half_life_days: float) -> Floats:
    """A game counts half as much in training for every `half_life_days` of age."""
    days = rows["game_date"].to_physical().to_numpy().astype(float)
    weights: Floats = 0.5 ** ((days.max() - days) / half_life_days)
    return weights


def train(rows: pl.DataFrame, recipe: Recipe | None = None, threads: int = 1) -> PlayerModel:
    """Learn from finished games. `rows` may hold everyone who was available."""
    recipe = recipe or Recipe()
    rows = rows.filter(pl.col("played") & (pl.col("x_games_ever") >= MIN_GAMES))
    features = feature_names(rows)
    x = rows.select(features).to_numpy()
    weights = recency_weights(rows, recipe.half_life_days)

    def fit(target: Floats, start: Floats, objective: str) -> list[lgb.Booster]:
        data = lgb.Dataset(x, target, weight=weights, init_score=start, free_raw_data=False)
        shared = {**SETTINGS, "objective": objective, "num_threads": threads}
        return [
            lgb.train({**shared, **trees.settings(), "seed": seed}, data, trees.rounds)
            for seed, trees in enumerate(recipe.trees, start=FIRST_SEED)
        ]

    played, usual = rows["minutes"].to_numpy(), rows["x_minutes_in_role"].to_numpy()
    minutes = fit(played, usual, "regression")
    expected_minutes = np.clip(usual + _raw(minutes, x), 1, 46)
    regular = rows["x_minutes_recent"].to_numpy() >= 15
    playing_time = fit_playing_time(played[regular], expected_minutes[regular])
    outcomes = playing_time.outcomes(expected_minutes[regular])
    stats, simple, spreads = {}, {}, {}
    results: dict[str, tuple[Floats, Floats]] = {}
    for stat in STATS:
        actual, start = rows[stat].to_numpy().astype(float), starting_point(rows, stat)
        stats[stat] = fit(actual, np.log(start), "poisson")
        simple[stat] = fit_simple(x, actual, start, weights)
        expected = start * _blend(stats[stat], simple[stat], recipe.simple_share, x)
        results[stat] = actual, expected
    for name, parts in COMBOS.items():
        results[name] = (
            np.sum([results[part][0] for part in parts], axis=0),
            np.sum([results[part][1] for part in parts], axis=0),
        )
    # A combined stat gets its own spread, since its parts rise and fall together.
    for name, (actual, expected) in results.items():
        spreads[name] = fit_spread(actual[regular], expected[regular], weights[regular], outcomes)
    return PlayerModel(
        features=features,
        minutes=minutes,
        stats=stats,
        simple=simple,
        simple_share=recipe.simple_share,
        spreads=spreads,
        playing_time=playing_time,
        typical=dict(zip(features, x.mean(axis=0).tolist(), strict=True)),
    )
