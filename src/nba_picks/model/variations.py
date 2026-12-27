"""Random changes to a recipe, each with a few plain words that say what it did."""

from dataclasses import replace

import numpy as np

from nba_picks.model.games import MARGIN_FEATURES, TOTAL_FEATURES
from nba_picks.model.recipe import Blend, Recipe, Straight, Trees

MAX_TREES = 4
LEAVES = (7, 15, 23, 31, 47)
MIN_DATA = (200, 400, 800, 1600)
RATES = (0.04, 0.06, 0.08, 0.11)
SHARES = (0.25, 0.4, 0.6)
PENALTIES = (5.0, 20.0, 60.0)
HALF_LIVES = (365.0, 540.0, 730.0, 1100.0, 1800.0)
NETWORK_SHARES = (0.0, 0.15, 0.25, 0.35, 0.5)
CAUTIONS = (3.0, 10.0, 30.0, 60.0, 100.0, 200.0)
FACTORS = {
    "net": "how good both teams are",
    "points": "points scored and allowed",
    "power": "strength against past opponents",
    "pace": "how fast both teams play",
    "talent": "who is available",
    "talent_change": "who is missing tonight",
    "plus_minus": "how teams do with these players on",
    "rest": "days of rest",
    "busy": "busy schedules",
    "travel": "travel",
    "altitude": "altitude",
    "playoffs": "the playoffs",
    "league_points": "league-wide scoring lately",
    "league_surprise": "league-wide surprises lately",
}


def _other[T](random: np.random.Generator, choices: tuple[T, ...], now: T) -> T:
    left = [each for each in choices if each != now]
    return left[int(random.integers(len(left)))]


def _limited(rounds: float) -> int:
    return max(40, min(500, round(rounds)))


def _change_trees(random: np.random.Generator, trees: Trees) -> tuple[Trees, str]:
    match int(random.integers(7)):
        case 0:
            leaves = _other(random, LEAVES, trees.leaves)
            words = "more detailed trees" if leaves > trees.leaves else "simpler trees"
            return replace(trees, leaves=leaves), words
        case 1:
            least = _other(random, MIN_DATA, trees.min_data)
            words = "needs more" if least > trees.min_data else "needs fewer"
            return replace(trees, min_data=least), f"{words} games to see a pattern"
        case 2:
            rate = _other(random, RATES, trees.rate)
            rounds = _limited(trees.rounds * trees.rate / rate)
            words = "faster" if rate > trees.rate else "slower"
            return replace(trees, rate=rate, rounds=rounds), f"learns {words}"
        case 3:
            longer = bool(random.integers(2))
            rounds = _limited(trees.rounds * (1.35 if longer else 0.74))
            return replace(trees, rounds=rounds), f"{'more' if longer else 'fewer'} trees"
        case 4:
            share = _other(random, SHARES, trees.features)
            words = "more" if share > trees.features else "fewer"
            return replace(trees, features=share), f"each tree sees {words} factors"
        case 5:
            l2 = _other(random, PENALTIES, trees.l2)
            return replace(trees, l2=l2), f"{'more' if l2 > trees.l2 else 'less'} cautious trees"
        case _:
            words = "carefully chosen splits" if trees.extra else "random splits"
            return replace(trees, extra=not trees.extra), words


def _change_blend(random: np.random.Generator, blend: Blend) -> tuple[Blend, str]:
    """One random change, and what it is in plain words."""
    trees = list(blend.trees)
    at = int(random.integers(len(trees)))
    pick = random.random()
    if pick < 0.12:
        share = round(float(blend.simple_share + random.choice([-0.1, 0.1])), 2)
        share = min(0.8, max(0.0, share))
        words = "more" if share > blend.simple_share else "less"
        return replace(blend, simple_share=share), f"{words} weight on the straight-line model"
    if pick < 0.24:
        half_life = _other(random, HALF_LIVES, blend.half_life_days)
        words = "less" if half_life > blend.half_life_days else "more"
        return replace(blend, half_life_days=half_life), f"{words} focus on recent seasons"
    if pick < 0.36 and len(trees) < MAX_TREES:
        added, words = _change_trees(random, trees[at])
        return replace(blend, trees=(*trees, added)), f"one more set of trees, {words}"
    if pick < 0.44 and len(trees) > 1:
        del trees[at]
        return replace(blend, trees=tuple(trees)), "one set of trees fewer"
    trees[at], words = _change_trees(random, trees[at])
    return replace(blend, trees=tuple(trees)), words


def _change_straight(
    random: np.random.Generator, line: Straight, factors: list[str]
) -> tuple[Straight, str]:
    pick = random.random()
    if pick < 0.25:
        half_life = _other(random, HALF_LIVES, line.half_life_days)
        words = "less" if half_life > line.half_life_days else "more"
        return replace(line, half_life_days=half_life), f"{words} focus on recent seasons"
    if pick < 0.5:
        caution = _other(random, CAUTIONS, line.caution)
        words = "more" if caution > line.caution else "less"
        return replace(line, caution=caution), f"{words} cautious"
    factor = factors[int(random.integers(len(factors)))]
    name = FACTORS[factor.removeprefix("edge_").removeprefix("level_")]
    if factor in line.without:
        left = tuple(each for each in line.without if each != factor)
        return replace(line, without=left), f"looks at {name} again"
    return replace(line, without=tuple(sorted((*line.without, factor)))), f"ignores {name}"


def main_stats(recipe: Recipe, random: np.random.Generator) -> tuple[Recipe, str]:
    if random.random() < 0.08:
        now = recipe.main.network_share
        share = _other(random, NETWORK_SHARES, now)
        words = f"{'more' if share > now else 'less'} weight on the neural network"
        return replace(recipe, main=replace(recipe.main, network_share=share)), words
    blend, words = _change_blend(random, recipe.main)
    return replace(recipe, main=blend), words


def small_stats(recipe: Recipe, random: np.random.Generator) -> tuple[Recipe, str]:
    blend, words = _change_blend(random, recipe.small)
    return replace(recipe, small=blend), words


def games(recipe: Recipe, random: np.random.Generator) -> tuple[Recipe, str]:
    if random.integers(2):
        line, words = _change_straight(random, recipe.margin, MARGIN_FEATURES)
        return replace(recipe, margin=line), f"winning margin: {words}"
    line, words = _change_straight(random, recipe.total, TOTAL_FEATURES)
    return replace(recipe, total=line), f"total points: {words}"
