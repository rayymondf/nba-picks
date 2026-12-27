from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from nba_picks.model import improve
from nba_picks.model import recipe as recipes
from nba_picks.model.recipe import Recipe, Trees


def test_a_recipe_survives_being_saved(tmp_path):
    assert recipes.load(tmp_path) == Recipe()
    changed = replace(Recipe(), trees=(Trees(leaves=7),), simple_share=0.5, version="3.4")
    recipes.save(tmp_path, changed)
    assert recipes.load(tmp_path) == changed
    recipes.path(tmp_path).write_text("not json")
    with pytest.raises(ValueError, match="delete it"):
        recipes.load(tmp_path)


def test_every_change_gives_a_usable_recipe_and_says_what_it_did():
    random, recipe = np.random.default_rng(1), Recipe()
    for _ in range(500):
        changed, words = improve.mutate(recipe, random)
        assert words and 1 <= len(changed.trees) <= improve.MAX_TREES
        assert 0 <= changed.simple_share <= 0.6
        assert all(40 <= trees.rounds <= 500 for trees in changed.trees)
        recipe = changed


def frame(losses):
    return pl.DataFrame({"game_id": range(len(losses)), "player_id": 1, "loss": losses})


def test_smaller_mistakes_are_a_gain_and_luck_is_measured():
    ours = np.full(400, 1.0)
    noise = np.random.default_rng(2).normal(0, 0.1, 400)
    better = improve.compare([frame(ours)], [frame(ours - 0.05 + noise)])
    same = improve.compare([frame(ours)], [frame(ours + noise)])
    assert better.share == pytest.approx(0.05, abs=0.02) and better.strength > 5
    assert abs(same.strength) < 3


def test_blocks_come_from_past_seasons_and_change_every_night():
    days = [
        date(year, 10, 25) + timedelta(days=n) for year in (2024, 2025, 2026) for n in range(170)
    ]
    seasons = [year for year in (2025, 2026, 2027) for _ in range(170)]
    rows = pl.DataFrame({"game_date": days, "season": seasons})
    tonight = improve.blocks(rows, 2027, date(2026, 12, 27))
    assert len(tonight) == improve.BLOCKS
    assert max(end for _, end in tonight) < date(2026, 10, 25)
    assert tonight != improve.blocks(rows, 2027, date(2026, 12, 28))


def test_training_goes_on_after_a_restart_on_the_same_night(tmp_path):
    path, basis = tmp_path / "progress.json", ["2026-12-27", "2026-12-26", "recipe"]
    assert improve.load_progress(path, basis) == []
    changed, words = improve.mutate(Recipe(), np.random.default_rng(3))
    tried = [improve.Tried(changed, words, improve.Gain(0.0002, 0.0001))]
    improve.save_progress(path, basis, tried)
    assert improve.load_progress(path, basis) == tried
    assert improve.load_progress(path, ["2026-12-28", *basis[1:]]) == []
    path.write_text("{")
    assert improve.load_progress(path, basis) == []
