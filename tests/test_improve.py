from dataclasses import asdict, fields
from datetime import UTC, date, datetime, timedelta

import numpy as np
import polars as pl
import pytest
from lightgbm.basic import LightGBMError

from nba_picks.model import improve, variations
from nba_picks.model import recipe as recipes
from nba_picks.model.games import MARGIN_FEATURES, TOTAL_FEATURES
from nba_picks.model.recipe import Blend, Recipe, Straight, Trees
from nba_picks.service.schedule import training_hours


def test_a_recipe_survives_being_saved(tmp_path):
    assert recipes.load(tmp_path) == Recipe()
    changed = Recipe(
        main=Blend((Trees(leaves=7),), 0.5),
        total=Straight(caution=60, without=("level_talent",)),
        version="3.4",
    )
    recipes.save(tmp_path, changed)
    assert recipes.load(tmp_path) == changed
    assert changed.next() == "3.5"
    recipes.path(tmp_path).write_text("not json")
    with pytest.raises(ValueError, match="delete it"):
        recipes.load(tmp_path)


def test_a_recipe_from_an_older_app_still_works(tmp_path):
    old = {"trees": [asdict(Trees(leaves=7))], "simple_share": 0.4, "half_life_days": 540.0}
    recipes.write_json(recipes.path(tmp_path), old | {"version": "3.2"})
    assert recipes.load(tmp_path) == Recipe(Blend((Trees(leaves=7),), 0.4, 540.0), version="3.2")


def test_a_recipe_from_before_the_network_gets_it(tmp_path):
    old = asdict(Recipe(main=Blend((Trees(leaves=7),), 0.4), version="3.3"))
    del old["main"]["network_share"]
    recipes.write_json(recipes.path(tmp_path), old)
    main = Blend((Trees(leaves=7),), 0.4, network_share=0.25)
    assert recipes.load(tmp_path) == Recipe(main=main, version="3.4")


@pytest.mark.parametrize("area", improve.AREAS, ids=lambda area: area.name)
def test_every_change_gives_a_usable_recipe_and_says_what_it_did(area):
    random, recipe = np.random.default_rng(1), Recipe()
    for _ in range(500):
        changed, words = area.change(recipe, random)
        touched = {
            f.name for f in fields(Recipe) if getattr(changed, f.name) != getattr(recipe, f.name)
        }
        assert words and touched <= set(
            area.parts
        )  # one search never touches what another one tests
        for blend in (changed.main, changed.small):
            assert 1 <= len(blend.trees) <= variations.MAX_TREES
            assert 0 <= blend.simple_share <= 0.8
            assert 0 <= blend.network_share <= 0.5
            assert all(40 <= trees.rounds <= 500 for trees in blend.trees)
        recipe = changed


def test_a_test_waits_when_the_memory_is_full(monkeypatch):
    monkeypatch.setattr(improve, "WAIT", 0)
    later = datetime.now(UTC) + timedelta(hours=1)
    problems = [MemoryError(), LightGBMError("bad allocation")]

    def job():
        if problems:
            raise problems.pop()
        return "done"

    assert improve.patiently(job, later) == "done"

    def broken(error):
        raise error

    with pytest.raises(LightGBMError, match="label"):
        improve.patiently(lambda: broken(LightGBMError("wrong label")), later)
    with pytest.raises(MemoryError):
        improve.patiently(lambda: broken(MemoryError()), datetime.now(UTC))


def test_every_factor_of_a_game_has_a_plain_name():
    for factor in (*MARGIN_FEATURES, *TOTAL_FEATURES):
        assert factor.removeprefix("edge_").removeprefix("level_") in variations.FACTORS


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
    changed, words = improve.MAIN.change(Recipe(), np.random.default_rng(3))
    tried = [improve.Tried(changed, words, improve.Gain(0.0002, 0.0001))]
    improve.save_progress(path, basis, tried)
    assert improve.load_progress(path, basis) == tried
    assert improve.load_progress(path, ["2026-12-28", *basis[1:]]) == []
    path.write_text("{")
    assert improve.load_progress(path, basis) == []


def test_the_halves_cover_the_last_two_full_seasons():
    days = [
        date(year, 10, 25) + timedelta(days=n) for year in (2024, 2025, 2026) for n in range(60)
    ]
    seasons = [year for year in (2025, 2026, 2027) for _ in range(60)]
    halves = improve.halves(pl.DataFrame({"game_date": days, "season": seasons}), 2027)
    assert len(halves) == improve.BLOCKS
    assert halves[0][1] == halves[1][0] and halves[1][1] <= halves[2][0]
    assert sum((end - start).days for start, end in halves) == 120


def test_one_search_never_undoes_what_another_one_found(tmp_path):
    recipes.write_json(recipes.path(tmp_path), asdict(Recipe()))
    small = Recipe(small=Blend((Trees(leaves=7),), 0.6))
    improve._put_to_use(tmp_path, improve.SMALL, small)
    saved = improve._put_to_use(tmp_path, improve.GAMES, Recipe(total=Straight(caution=60)))
    assert saved == recipes.load(tmp_path)
    assert (saved.small, saved.total.caution, saved.version) == (small.small, 60, "3.6")


def test_training_ends_at_seven_unless_one_morning_was_made_longer():
    six, tomorrow = (datetime(2026, 12, day, 6, tzinfo=UTC) for day in (27, 28))
    longer = "run 5, train 2026-12-27 until 11"
    assert training_hours(six, "run 5") == 1
    assert training_hours(six, longer) == 5
    assert training_hours(tomorrow, longer) == 1
    assert training_hours(six.replace(hour=12), longer) < 0
