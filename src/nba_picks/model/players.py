"""Predict a player's minutes and stats."""

from collections.abc import Collection
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import polars as pl

from nba_picks.model.chances import (
    PlayingTime,
    Spread,
    chance_of_tens,
    chance_over,
    fit_playing_time,
    fit_spread,
)
from nba_picks.model.deflections import steals_factor
from nba_picks.model.features import COMBOS, DOUBLES, SMALL_STATS, STATS
from nba_picks.model.history import Floats
from nba_picks.model.network import Network, fit_network
from nba_picks.model.recipe import Blend, Recipe, Trees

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
# Players who were questionable that day but played got this many minutes less than forecast.
DOUBTED_MINUTES = 0.5
POINTS_BELL = 0.4  # see `Spread.bell`, chosen on five past stretches of games
PARTS = 5  # past games are split in this many parts to forecast each from the others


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
    simple_share: dict[str, float]
    network: Network | None  # for the main stats
    network_share: float
    spreads: dict[str, Spread]
    playing_time: PlayingTime
    typical: dict[str, float]  # the average of each feature in the training games
    defender_effect: float  # how strongly threes follow `defender_threes`

    def predict(self, rows: pl.DataFrame) -> dict[str, Floats]:
        """Expected minutes and expected value of each stat, if the player plays."""
        x = rows.select(self.features).to_numpy()
        usual = rows["x_minutes_in_role"].to_numpy()
        more, factors = self.network.corrections(x) if self.network else (np.zeros(len(x)), {})
        extra = _mix(_raw(self.minutes, x), more, self.network_share)
        expected = {"minutes": np.clip(usual + extra, 1, 46)}
        for stat, boosters in self.stats.items():
            correction = _blend(boosters, self.simple[stat], self.simple_share[stat], x)
            if stat in factors:
                correction = _mix(correction, factors[stat], self.network_share)
            expected[stat] = starting_point(rows, stat, expected["minutes"]) * correction
        if "fg3m" in expected:
            expected["fg3m"] = expected["fg3m"] * self._guarded(rows)
        if "stl" in expected and "shown_steals" in rows.columns:
            expected["stl"] *= steals_factor(rows, expected["stl"], expected["minutes"])
        if "doubted" in rows.columns:
            minutes = expected["minutes"]
            kept = 1 - rows["doubted"].to_numpy() * DOUBTED_MINUTES / np.maximum(minutes, 5)
            expected = {name: values * kept for name, values in expected.items()}
        for name, parts in COMBOS.items():
            if name in self.spreads:
                expected[name] = np.sum([expected[part] for part in parts], axis=0)
        main = ("pts", "reb", "ast")
        if not set(main) <= set(expected):
            return expected
        tens = chance_of_tens(
            [expected[stat] for stat in main],
            [self.spreads[stat] for stat in main],
            self.playing_time.outcomes(expected["minutes"]),
        )
        return expected | {name: tens[least] for name, least in DOUBLES.items()}

    def _guarded(self, rows: pl.DataFrame) -> Floats:
        beyond = rows["defender_threes"].to_numpy() - self.typical["defender_threes"]
        result: Floats = np.exp(self.defender_effect * beyond)
        return result

    def chance_over(self, stat: str, line: Floats, expected: dict[str, Floats]) -> Floats:
        """`expected` is what `predict` returned for the same rows."""
        if stat in DOUBLES:  # it happens or not, so the only line is 0.5
            result: Floats = np.where(line < 0, 1.0, np.where(line < 1, expected[stat], 0.0))
            return result
        playing_time = self.playing_time.outcomes(expected["minutes"])
        return chance_over(line, expected[stat], self.spreads[stat], playing_time)


def fit_defenders(allows: Floats, actual: Floats, expected: Floats, weights: Floats) -> float:
    """One number: how much of what defenders allowed before shows up in the next game."""
    z = np.column_stack([np.ones(len(allows)), allows - np.average(allows, weights=weights)])
    slopes = np.zeros(2)
    for _ in range(6):
        mean = weights * expected * np.exp(z @ slopes)
        curvature = (z * mean[:, None]).T @ z + 1e-6 * np.eye(2)
        slopes = slopes + np.linalg.solve(curvature, z.T @ (weights * actual - mean))
    return float(slopes[1])


def _raw(boosters: list[lgb.Booster], x: Floats) -> Floats:
    """The average of several sets of trees, whose mistakes partly cancel out."""
    each = [np.asarray(booster.predict(x, raw_score=True), dtype=float) for booster in boosters]
    result: Floats = np.mean(each, axis=0)
    return result


def _blend(boosters: list[lgb.Booster], simple: Simple, share: float, x: Floats) -> Floats:
    trees: Floats = np.exp(_raw(boosters, x))
    return (1 - share) * trees + share * simple.correction(x)


def _mix(ours: Floats, network: Floats, share: float) -> Floats:
    return (1 - share) * ours + share * network


def starting_point(rows: pl.DataFrame, stat: str, minutes: Floats) -> Floats:
    """The player's usual rate over tonight's minutes. The model learns corrections to it."""
    result: Floats = np.maximum(rows[f"x_{stat}_rate"].to_numpy() * minutes, 0.02)
    return result


def feature_names(rows: pl.DataFrame) -> list[str]:
    return [name for name in rows.columns if name.startswith("x_")]


def _honest_minutes(
    rows: pl.DataFrame, x: Floats, weights: Floats, sets: tuple[Trees, ...], threads: int
) -> Floats:
    """Expected minutes for past games, each from a model that did not see that game.

    The stats start from these. A forecast for a game the model has seen is too good, and
    the stats would learn to trust the minutes more than they can on a new night.
    """
    part = rows["game_id"].rank("dense").to_numpy() % PARTS
    played, usual = rows["minutes"].to_numpy(), rows["x_minutes_in_role"].to_numpy()
    shared = {**SETTINGS, "objective": "regression", "num_threads": threads}
    result = np.zeros(len(rows))
    for each in range(PARTS):
        here = part == each
        rest = lgb.Dataset(
            x[~here], played[~here] - usual[~here], weight=weights[~here],
            params={"max_bin": SETTINGS["max_bin"], "feature_pre_filter": False, "verbosity": -1},
        )  # fmt: skip
        boosters = [
            lgb.train({**shared, **trees.settings(), "seed": seed}, rest, trees.rounds)
            for seed, trees in enumerate(sets, start=FIRST_SEED)
        ]
        result[here] = usual[here] + _raw(boosters, x[here])
    return np.clip(result, 1, 46)


def recency_weights(rows: pl.DataFrame, half_life_days: float) -> Floats:
    """A game counts half as much in training for every `half_life_days` of age."""
    days = rows["game_date"].to_physical().to_numpy().astype(float)
    weights: Floats = 0.5 ** ((days.max() - days) / half_life_days)
    return weights


def train(
    rows: pl.DataFrame,
    recipe: Recipe | None = None,
    threads: int = 1,
    targets: Collection[str] = (*STATS, *SMALL_STATS),
) -> PlayerModel:
    """Learn from finished games. `rows` may hold everyone who was available."""
    recipe = recipe or Recipe()
    rows = rows.filter(pl.col("played") & (pl.col("x_games_ever") >= MIN_GAMES))
    features = feature_names(rows)
    x = rows.select(features).to_numpy()
    blends = {stat: recipe.small if stat in SMALL_STATS else recipe.main for stat in targets}
    ages = {
        blend: recency_weights(rows, blend.half_life_days) for blend in (recipe.main, recipe.small)
    }
    weights = ages[recipe.main]
    # Sorting every factor into bins is slow, so it is done once for all the stats.
    binning = {"max_bin": SETTINGS["max_bin"], "feature_pre_filter": False, "verbosity": -1}
    data = lgb.Dataset(x, np.zeros(len(x)), weight=weights, params=binning).construct()

    def fit(target: Floats, start: Floats, objective: str, blend: Blend) -> list[lgb.Booster]:
        data.set_label(target)
        data.set_weight(ages[blend])
        data.set_init_score(start)
        shared = {**SETTINGS, "objective": objective, "num_threads": threads}
        return [
            lgb.train({**shared, **trees.settings(), "seed": seed}, data, trees.rounds)
            for seed, trees in enumerate(blend.trees, start=FIRST_SEED)
        ]

    played, usual = rows["minutes"].to_numpy(), rows["x_minutes_in_role"].to_numpy()
    minutes = fit(played, usual, "regression", recipe.main)
    honest = _honest_minutes(rows, x, weights, recipe.main.trees[-2:], threads)
    share, network = recipe.main.network_share, None
    more, factors = np.zeros(len(x)), dict[str, Floats]()
    main = [stat for stat in blends if stat in STATS]
    if share and main:
        actual_and_start = {
            stat: (rows[stat].to_numpy().astype(float), starting_point(rows, stat, honest))
            for stat in main
        }
        network = fit_network(x, played - usual, actual_and_start, weights)
        more, factors = network.corrections(x)
    else:
        share = 0.0
    expected_minutes = np.clip(usual + _mix(_raw(minutes, x), more, share), 1, 46)
    regular = rows["x_minutes_recent"].to_numpy() >= 15
    playing_time = fit_playing_time(played[regular], expected_minutes[regular])
    outcomes = playing_time.outcomes(expected_minutes[regular])
    stats, simple, spreads = {}, {}, {}
    results: dict[str, tuple[Floats, Floats]] = {}
    for stat, blend in blends.items():
        actual, start = rows[stat].to_numpy().astype(float), starting_point(rows, stat, honest)
        stats[stat] = fit(actual, np.log(start), "poisson", blend)
        simple[stat] = fit_simple(x, actual, start, ages[blend])
        correction = _blend(stats[stat], simple[stat], blend.simple_share, x)
        if stat in factors:
            correction = _mix(correction, factors[stat], share)
        results[stat] = actual, start * correction
    allows = rows["defender_threes"].to_numpy()
    usual_allowed = float(np.average(allows, weights=weights))
    defender_effect = 0.0
    if "fg3m" in results:
        actual, expected = results["fg3m"]
        defender_effect = fit_defenders(allows, actual, expected, weights)
        results["fg3m"] = actual, expected * np.exp(defender_effect * (allows - usual_allowed))
    for name, parts in COMBOS.items():
        if not set(parts) <= set(results):
            continue
        results[name] = (
            np.sum([results[part][0] for part in parts], axis=0),
            np.sum([results[part][1] for part in parts], axis=0),
        )
    # A combined stat gets its own spread, since its parts rise and fall together.
    for name, (actual, expected) in results.items():
        blend = blends[COMBOS.get(name, (name,))[0]]
        spreads[name] = fit_spread(
            actual[regular], expected[regular], ages[blend][regular], outcomes,
            bell=POINTS_BELL if "pts" in COMBOS.get(name, (name,)) else 0.0,
        )  # fmt: skip
    return PlayerModel(
        features=features,
        minutes=minutes,
        stats=stats,
        simple=simple,
        simple_share={stat: blend.simple_share for stat, blend in blends.items()},
        network=network,
        network_share=share,
        spreads=spreads,
        playing_time=playing_time,
        typical=dict(zip(features, x.mean(axis=0).tolist(), strict=True))
        | {"defender_threes": usual_allowed},
        defender_effect=defender_effect,
    )
