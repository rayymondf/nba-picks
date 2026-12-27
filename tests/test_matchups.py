from datetime import date, timedelta
from typing import NamedTuple

import httpx
import numpy as np
import polars as pl
import pytest

from nba_picks.config import Settings
from nba_picks.model import players, tonight
from nba_picks.model.defenders import KINDS, defender_threes
from nba_picks.model.features import Features
from nba_picks.stats import hoopr, matchups
from nba_picks.stats.refresh import refresh_stats

DAY = date(2026, 12, 1)


class Trained(NamedTuple):
    defender_effect: float


def box():
    names = [(1, 10, "DET", True, "Tobias Harris"), (2, 20, "NY", False, "Luka Dončić Jr.")]
    return pl.DataFrame(
        [
            {
                "game_id": 5, "game_date": DAY, "player_id": player, "team_id": team,
                "team": code, "is_home": home, "player_name": name,
            }
            for player, team, code, home, name in names
        ]
    )  # fmt: skip


def raw():
    pairs = pl.DataFrame(
        {
            "game_id": ["0022600001", "0022600001"],
            "off_first_name": ["Tobias", "Nobody"],
            "off_family_name": ["Harris", "Known"],
            "def_first_name": ["Luka", "Luka"],
            "def_family_name": ["Doncic", "Doncic"],
            "partial_possessions": [12.5, 3.0],
            "matchup_three_pointers_attempted": [2, 1],
        }
    )
    games = pl.DataFrame(
        {
            "game_id": ["0022600001"],
            "game_date": [DAY.isoformat()],
            "home_team_abbreviation": ["DET"],
        }
    )
    return pairs, games


def test_pairs_get_the_ids_of_the_other_tables():
    pairs, games = raw()
    table = matchups.build(pairs.lazy(), games.lazy(), box())
    assert table.rows() == [(5, 1, 2, 12.5, 2)]
    assert table.schema == matchups.EMPTY.schema


def test_a_failed_download_leaves_the_app_working(tmp_path, monkeypatch, caplog):
    def refuse(*_):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(hoopr, "download", refuse)
    matchups.refresh(tmp_path, [2027], 2027)
    assert "no matchups for season 2027" in caplog.text
    assert matchups.load(tmp_path, [2027]).is_empty()


def test_turning_them_off_removes_the_files_even_without_internet(tmp_path, monkeypatch):
    def refuse(*_):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(hoopr, "update", refuse)
    for folder in ("raw/matchups", "raw/matchup_games", "tables/matchups", "tables/shots"):
        (tmp_path / folder).mkdir(parents=True)
    for on, left in ((True, 6), (False, 3)):
        with pytest.raises(httpx.ConnectError):
            refresh_stats(Settings(data_dir=tmp_path, matchups=on, _env_file=None))
        assert len(list(tmp_path.rglob("*"))) == left


@pytest.mark.parametrize("line", ["MATCHUPS=false", "MATCHUPS=true", ""])
def test_the_setting_is_read_from_the_env_file(tmp_path, monkeypatch, line):
    monkeypatch.delenv("MATCHUPS", raising=False)
    (tmp_path / ".env").write_text(line)
    assert Settings(_env_file=tmp_path / ".env").matchups is (line != "MATCHUPS=false")


def test_the_model_trains_again_when_they_are_turned_on_or_off(tmp_path, monkeypatch):
    trained = []

    def train(past, recipe):
        used = bool(past.players["defender_threes"].sum())
        trained.append(used)
        return tonight.Models(
            DAY, Trained(0.5 if used else 0.0), None, None, recipe, halves=[None] * tonight.HALVES
        )

    monkeypatch.setattr(tonight, "train", train)
    for allows in (0.1, 0.1, 0.0, 0.0, 0.1):
        past = Features(pl.DataFrame({"defender_threes": [0.0, allows]}), None)
        tonight._saved_or_trained(tmp_path / "models" / "day.pkl", past, "recipe")
    assert trained == [True, False, True]


def slate(days=30):
    """Two teams of two. Player 21 lets nobody shoot threes and 22 lets everybody."""
    rows, pairs = [], []
    for number in range(days):
        for player in (11, 12, 21, 22):
            rows.append(
                {
                    "game_id": number, "game_date": DAY + timedelta(days=number), "season": 2027,
                    "player_id": player, "team_id": player // 10, "group": 1,
                    "x_minutes_in_role": 30.0, "x_fg3a_rate": 0.2,
                    # 11 and 21 are scorers, 12 and 22 are rebounders.
                    **{name: middle for name, (middle, _) in KINDS.items()},
                    "x_pts_rate": 0.658 if player % 10 == 1 else 0.258,
                    "x_reb_rate": 0.038 if player % 10 == 1 else 0.33,
                }
            )  # fmt: skip
        for player, defender, threes in ((11, 21, 0), (12, 22, 9), (21, 11, 6), (22, 12, 6)):
            pairs.append((number, player, defender, 60.0, threes))
    table = pl.DataFrame(pairs, matchups.EMPTY.schema, orient="row")
    return pl.DataFrame(rows), table


def test_the_likely_defender_decides_and_later_games_do_not():
    rows, pairs = slate()
    allowed = rows.select("game_id", "player_id").with_columns(v=defender_threes(rows, pairs))
    last = dict(allowed.filter(pl.col("game_id") == 29).select("player_id", "v").iter_rows())
    assert last[11] < -0.2  # guarded by 21
    assert last[12] > 0.2
    first = allowed.filter(pl.col("game_id") == 0)["v"].to_list()
    assert first == [0, 0, 0, 0]
    changed = pairs.with_columns(
        threes_tried=pl.when(pl.col("game_id") >= 20).then(30).otherwise(pl.col("threes_tried"))
    ).cast(matchups.EMPTY.schema)
    again = defender_threes(rows, changed)
    known = (rows["game_id"] <= 20).to_numpy()
    np.testing.assert_allclose(again[known], allowed["v"].to_numpy()[known])
    assert not defender_threes(rows, matchups.EMPTY).any()


def test_the_effect_of_defenders_is_found():
    random = np.random.default_rng(1)
    allows = random.normal(0, 0.1, 40_000)
    expected = np.full(len(allows), 2.0)
    threes = random.poisson(expected * np.exp(0.5 * allows))
    found = players.fit_defenders(allows, threes, expected, np.ones(len(allows)))
    assert found == pytest.approx(0.5, abs=0.12)
    assert players.fit_defenders(np.zeros(100), threes[:100], expected[:100], np.ones(100)) == 0
