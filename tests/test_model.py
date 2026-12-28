from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from nba_picks.model import games, players, starters, tonight
from nba_picks.model import recipe as recipes
from nba_picks.model.chances import (
    Spread,
    chance_of_tens,
    chance_over,
    fit_playing_time,
    fit_spread,
)
from nba_picks.model.deflections import recent_deflections, steals_factor
from nba_picks.model.evaluate import add_baselines
from nba_picks.model.features import STATS, build, with_combos
from nba_picks.model.history import past_sums, shrink
from nba_picks.model.recipe import Blend, Recipe, Trees
from nba_picks.stats import tables
from nba_picks.stats.names import nickname

START = date(2025, 11, 1)
DAYS = 50


def league(seed=1):
    """Six teams of eight players, playing every other day. Player 1 of each team is best."""
    random = np.random.default_rng(seed)
    box, shots, schedule = [], [], []
    for number in range(DAYS):
        day = START + timedelta(days=2 * number)
        order = np.roll(np.arange(1, 7), number % 5)
        for home, away in ((order[0], order[3]), (order[1], order[4]), (order[2], order[5])):
            game = number * 10 + int(home)
            season = 2026
            schedule.append(
                (
                    game,
                    season,
                    2,
                    day,
                    int(home),
                    int(away),
                    f"City T{home}",
                    f"City T{away}",
                    False,
                    True,
                    19.5,
                    number % 3 == 0,
                )
            )
            sides = {int(home): [], int(away): []}
            for team in sides:
                for slot in range(1, 9):
                    minutes = float(
                        random.integers(28, 37) if slot <= 5 else random.integers(10, 25)
                    )
                    points = int(random.poisson(minutes * (0.9 if slot == 1 else 0.4)))
                    sides[team].append((team * 10 + slot, slot, minutes, points))
            for team, other in ((int(home), int(away)), (int(away), int(home))):
                score = sum(p[3] for p in sides[team])
                allowed = sum(p[3] for p in sides[other])
                for player, slot, minutes, points in sides[team]:
                    counts = random.poisson(3, 9)
                    box.append(
                        {
                            "game_id": game, "season": season, "season_type": 2, "game_date": day,
                            "player_id": player, "player_name": f"Player {player}",
                            "position": "GFC"[slot % 3], "team_id": team, "team": f"T{team}",
                            "opponent_id": other, "opponent": f"T{other}",
                            "is_home": team == int(home), "starter": slot <= 5,
                            "did_not_play": False, "reason": "COACH'S DECISION",
                            "minutes": minutes, "fgm": points // 2, "fga": points,
                            "fg3m": int(counts[0]), "fg3a": int(counts[0] + 4), "ftm": 2, "fta": 3,
                            "oreb": 1, "dreb": int(counts[1]), "reb": int(counts[1]) + 1,
                            "ast": int(counts[2]), "stl": 1, "blk": 1, "tov": 1, "pf": 2,
                            "pts": points, "team_score": score, "opponent_score": allowed,
                            "plus_minus": float(score - allowed), "complete": True,
                        }
                    )  # fmt: skip
                    for zone in ("rim", "paint_short", "mid", "three"):
                        shots.append(
                            {
                                "game_id": game, "season": season, "game_date": day,
                                "player_id": player, "team_id": team, "defense_id": other,
                                "zone": zone, "made": bool(random.random() < 0.5),
                                "assisted": False, "driving": False, "pullup": False,
                                "transition": False, "heave": False,
                            }
                        )  # fmt: skip
    names = ["game_id", "season", "season_type", "game_date", "home_id", "away_id",
             "home_name", "away_name",
             "neutral_site", "completed", "tip_hour", "national_tv"]  # fmt: skip
    return pl.DataFrame(box), pl.DataFrame(shots), pl.DataFrame(schedule, names, orient="row")


@pytest.fixture(scope="module")
def data():
    return league()


@pytest.fixture(scope="module")
def built(data):
    return build(*data)


def test_past_sums_fade_and_never_include_the_same_day():
    group = np.array([1, 1, 1, 1, 2])
    day = np.array([1, 2, 2, 3, 3])
    season = np.array([1, 1, 1, 2, 2])
    values = np.array([[8.0], [2.0], [2.0], [5.0], [9.0]])
    # Half-life of one game: 8 is worth 4 the next day. Then (4 + 2 + 2) / 2, times the carry.
    result = past_sums(group, day, season, values, 1.0, 0.5)
    assert result[:, 0].tolist() == [0, 4, 4, 2, 0]


def test_shrink_moves_small_samples_toward_the_prior():
    assert shrink(np.array([30.0]), np.array([10.0]), 1.0, 10.0).tolist() == [2.0]


def test_later_results_never_reach_earlier_features(data, built):
    box, shots, schedule = data
    cut = START + timedelta(days=60)
    late = pl.col("game_date") >= cut
    changed = box.with_columns(
        [pl.when(late).then(pl.col(c) * 3 + 1).otherwise(pl.col(c)).alias(c)
         for c in ("minutes", "pts", "reb", "ast", "fg3m", "fga", "tov", "plus_minus", "team_score",
                   "opponent_score")]
    )  # fmt: skip
    changed_shots = shots.with_columns(made=pl.when(late).then(True).otherwise(pl.col("made")))
    again = build(changed, changed_shots, schedule)
    known = pl.col("game_date") <= cut  # the cut day itself must not see its own results
    x = pl.col("^x_.*$")
    before, after = (f.players.filter(known).select(x.cast(pl.Float64)) for f in (built, again))
    # Sums may differ in the last digit, because rows are added up in any order.
    np.testing.assert_allclose(after.to_numpy(), before.to_numpy(), rtol=0, atol=1e-9)
    t = pl.col("^(t|out)_.*$")
    assert again.games.filter(known).select(t).equals(built.games.filter(known).select(t))
    names = [*games.MARGIN_FEATURES, *games.TOTAL_FEATURES]
    first = games.build(built).filter(known).select(names)
    assert games.build(again).filter(known).select(names).equals(first)


def test_a_game_with_one_side_missing_is_refused_and_not_loaded(tmp_path, data):
    box, shots, schedule = data
    game = box["game_id"].max()
    gap = (pl.col("game_id") == game) & pl.col("is_home")
    with pytest.raises(ValueError, match="missing values"):
        build(box.filter(~gap), shots, schedule)
    path = tmp_path / "tables" / "player_games" / "2026.parquet"
    path.parent.mkdir(parents=True)
    box.with_columns(complete=~gap).write_parquet(path)
    assert game not in tables.load_box(tmp_path, [2026])["game_id"]


def test_a_missing_regular_is_counted(data):
    box, shots, schedule = data
    last = box["game_date"].max()
    without = box.filter(~((pl.col("player_id") == 11) & (pl.col("game_date") == last)))
    team = build(without, shots, schedule).games.filter(
        (pl.col("team_id") == 1) & (pl.col("game_date") == last)
    )
    usual = box.filter((pl.col("player_id") == 11) & (pl.col("game_date") < last)).tail(10)
    assert team.item(0, "out_pts") == pytest.approx(usual["pts"].mean())


def test_benched_by_the_coach_is_not_an_absence_and_is_not_dropped(data):
    box, shots, schedule = data
    last = box["game_date"].max()
    benched = (pl.col("player_id") == 11) & (pl.col("game_date") == last)
    result = build(
        box.with_columns(minutes=pl.when(benched).then(0.0).otherwise(pl.col("minutes"))),
        shots,
        schedule,
    )
    assert result.games.filter(pl.col("game_date") == last)["out_minutes"].sum() == 0
    row = result.players.filter(benched)
    assert row["played"].to_list() == [False]


def test_a_teammate_who_scores_from_passes_makes_assists_likelier(data):
    box, shots, schedule = data
    # Player 12 scores only from passes, everyone else in one of four baskets.
    assisted = (pl.col("player_id") == 12) | (pl.col("zone") == "rim")
    shots = shots.with_columns(assisted=pl.col("made") & assisted)
    last = box["game_date"].max()

    def set_up(box):
        rows = build(box, shots, schedule).players
        return rows.filter((pl.col("player_id") == 11) & (pl.col("game_date") == last)).row(
            0, named=True
        )

    tonight = pl.col("game_date") == last
    without = box.filter(~(tonight & (pl.col("player_id") == 12)))
    assert set_up(box)["x_set_up"] > 1.1 * set_up(without)["x_set_up"]
    assert set_up(box)["x_receivers"] > 1.1 * set_up(without)["x_receivers"]


def test_a_night_without_shots_on_file_does_not_count_as_a_night_without_passes(data):
    box, shots, schedule = data
    shots = shots.with_columns(assisted=pl.col("made"))
    last, before = box["game_date"].unique().sort(descending=True)[:2]
    fewer = shots.filter(pl.col("game_date") != before)
    whole, missing = (
        build(box, some, schedule).players.filter(pl.col("game_date") == last)["x_set_up"]
        for some in (shots, fewer)
    )
    assert missing.to_numpy() == pytest.approx(whole.to_numpy(), rel=0.03)


def test_chances_match_a_simulation():
    random = np.random.default_rng(3)
    ratios = np.array([[0.5, 1.0, 1.5]])
    spread = Spread(1.5, 0.02)
    mean = 20 * random.choice(ratios[0], 400_000)
    variance = 1.5 * mean + 0.02 * mean**2
    size = mean**2 / (variance - mean)
    simulated = random.negative_binomial(size, size / (size + mean))
    for line in (9.5, 20.5, 31.5):
        expected = chance_over(np.array([line]), np.array([20.0]), spread, ratios)[0]
        assert expected == pytest.approx((simulated > line).mean(), abs=0.004)


def test_a_push_is_not_a_win():
    spread = Spread(1.5, 0.0)
    whole = chance_over(np.array([20.0]), np.array([20.0]), spread)
    assert whole == chance_over(np.array([20.5]), np.array([20.0]), spread)


def test_a_bell_share_moves_the_middle_and_keeps_the_average():
    line, mean = np.arange(0.5, 90), np.full(90, 18.0)
    skewed, mixed = (chance_over(line, mean, Spread(1.5, 0.1, bell)) for bell in (0.0, 0.4))
    assert mixed.sum() == pytest.approx(skewed.sum(), rel=0.01)  # the sum is the average
    assert mixed[18] > skewed[18] + 0.01


def test_spread_and_playing_time_are_recovered():
    random = np.random.default_rng(4)
    expected = random.uniform(15, 36, 60_000)
    actual = expected * random.choice([0.8, 1.2], len(expected))
    time = fit_playing_time(actual, expected)
    assert time.ratios.std(axis=1) == pytest.approx(0.2, abs=0.01)
    mean = random.uniform(5, 30, len(expected))
    result = random.poisson(mean * actual / expected).astype(float)
    spread = fit_spread(result, mean, np.ones(len(mean)), time.outcomes(expected))
    assert spread.variance(np.array([15.0]))[0] == pytest.approx(15, rel=0.1)


def test_baselines_use_earlier_games_only(built):
    row = add_baselines(built.players).join(
        built.players.select("game_id", "player_id", "game_date", "pts"),
        on=["game_id", "player_id"],
    )
    mine = row.filter(pl.col("player_id") == 11).sort("game_date")
    assert mine["b_pts_season"][12] == pytest.approx(mine["pts"][:12].mean())
    assert mine["b_pts_ten"][12] == pytest.approx(mine["pts"][2:12].mean())


def test_the_model_finds_the_best_player(built):
    model = players.train(built.players)
    rows = built.players.filter(pl.col("game_date") == built.players["game_date"].max())
    expected = rows.with_columns(expected=pl.Series(model.predict(rows)["pts"]))
    best = expected.sort("expected", descending=True).unique("team_id", keep="first")
    assert set((best["player_id"] % 10).to_list()) == {1}


def save(folder, data, extra_day):
    box, shots, schedule = data
    coming = schedule.tail(3).with_columns(
        game_id=pl.col("game_id") + 1000, game_date=pl.lit(extra_day), completed=pl.lit(False)
    )
    for name, frame in {
        "player_games": box, "shots": shots, "schedule": pl.concat([schedule, coming])
    }.items():  # fmt: skip
        path = folder / "tables" / name / "2026.parquet"
        path.parent.mkdir(parents=True)
        frame.write_parquet(path)
    # Half the trees are plenty for this little league, and save a minute.
    recipes.save(folder, Recipe(main=Blend((Trees(rounds=60), Trees(rounds=60, extra=True)), 0.3)))


def test_forecast_drops_players_who_are_out(tmp_path, data):
    day = START + timedelta(days=2 * DAYS)
    save(tmp_path, data, day)
    normal = tonight.forecast(tmp_path, [2026], day, tonight.News(known=True))
    [saved] = (tmp_path / "models").iterdir()
    saved.write_bytes(saved.read_bytes()[:1000])  # as if the power went out while saving
    out = tonight.News(known=True, out=frozenset({"player 11"}))
    changed = tonight.forecast(tmp_path, [2026], day, out)
    assert len(normal.players) == 48
    assert set(normal.players["player_id"]) - set(changed.players["player_id"]) == {11}
    game = changed.games.filter((pl.col("team_id") == 1) | (pl.col("opponent_id") == 1))
    assert game.item(0, "edge_talent") != normal.games.filter(
        pl.col("game_id") == game.item(0, "game_id")
    ).item(0, "edge_talent")
    low, high = (normal.player_chance(21, "pts", line) for line in (20.5, 40.5))
    assert 0 < high < low < 1
    assert len(list((tmp_path / "models").iterdir())) == 1

    # Doubted earlier that day, so half a minute less, and everything else in proportion.
    doubted = tonight.News(known=True, doubted=frozenset({"player 21"}))
    less = tonight.forecast(tmp_path, [2026], day, doubted).players
    for name, same in (("player 21", False), ("player 22", True)):
        one, two = (f.filter(pl.col("plain") == name) for f in (normal.players, less))
        minutes = one.item(0, "expected_minutes"), two.item(0, "expected_minutes")
        assert minutes[0] - minutes[1] == pytest.approx(0 if same else 0.5)
        ratio = two.item(0, "expected_pts") / one.item(0, "expected_pts")
        assert ratio == pytest.approx(minutes[1] / minutes[0])


def test_named_starters_replace_last_games(data):
    box, _, schedule = data
    day = START + timedelta(days=2 * DAYS)
    slate = schedule.tail(3).with_columns(game_date=pl.lit(day))
    five = frozenset(f"player 1{slot}" for slot in (4, 5, 6, 7, 8))
    rows = tonight.expected_box(box, slate, day, tonight.News(known=True, starters=five))
    team = rows.filter((pl.col("team_id") == 1) & pl.col("starter"))
    assert sorted(team["player_id"]) == [14, 15, 16, 17, 18]
    assert rows.filter(pl.col("starter")).group_by("team_id").len()["len"].to_list() == [5] * 6


def test_a_traded_player_plays_for_the_team_that_lists_him(data):
    box, _, schedule = data
    day = START + timedelta(days=2 * DAYS)
    slate = schedule.tail(3).with_columns(pl.col("game_id") + 10**6, game_date=pl.lit(day))
    other = box.filter(pl.col("team_id") == 2)["team"][0]
    news = tonight.News(known=True, teams={"player 14": nickname(other), "nobody": "nowhere"})
    rows = tonight.expected_box(box, slate, day, news)
    assert rows.filter(pl.col("player_id") == 14)["team_id"].to_list() == [2]
    assert rows.filter(pl.col("player_id") == 15)["team_id"].to_list() == [1]


def test_a_named_starter_who_was_out_for_a_month_is_expected_again(data):
    box, _, schedule = data
    day = START + timedelta(days=2 * DAYS)
    slate = schedule.tail(3).with_columns(pl.col("game_id") + 10**6, game_date=pl.lit(day))
    long_ago = pl.col("game_date") < day - timedelta(days=tonight.ROSTER_DAYS + 1)
    box = box.filter((pl.col("player_id") != 14) | long_ago)
    five = frozenset(f"player 1{slot}" for slot in (4, 5, 6, 7, 8))
    for named, expected in ((frozenset[str](), False), (five, True)):
        news = tonight.News(known=True, starters=named, confirmed=named)
        rows = tonight.expected_box(box, slate, day, news)
        assert (14 in rows["player_id"].to_list()) == expected
    assert sorted(rows.filter((pl.col("team_id") == 1) & "starter")["player_id"]) == [
        14, 15, 16, 17, 18,
    ]  # fmt: skip


def test_reserves_who_were_not_in_uniform_lately_are_left_out(data):
    box, _, schedule = data
    day = START + timedelta(days=2 * DAYS)
    slate = schedule.tail(3).with_columns(pl.col("game_id") + 10**6, game_date=pl.lit(day))
    lately = schedule.filter((pl.col("home_id") == 1) | (pl.col("away_id") == 1))
    lately = lately.sort("game_date").tail(tonight.UNIFORM_GAMES)["game_id"].to_list()
    # The regular 11 and the reserve 18 both missed the last games, and nobody says why.
    away = pl.col("game_id").is_in(lately) & pl.col("player_id").is_in([11, 18])
    box = box.with_columns(
        minutes=pl.when(away).then(0).when(pl.col("player_id") == 18).then(4).otherwise("minutes"),
        reason=pl.when(away).then(pl.lit("NOT WITH TEAM")).otherwise("reason"),
    )
    for starters_named, expected in ((frozenset(), {11}), (frozenset({"player 18"}), {11, 18})):
        news = tonight.News(known=True, starters=starters_named)
        rows = tonight.expected_box(box, slate, day, news)
        assert set(rows["player_id"]) & {11, 18} == expected


def test_chances_to_start_follow_earlier_fives(data):
    box, _, schedule = data
    day = START + timedelta(days=2 * DAYS)
    slate = schedule.tail(3).with_columns(pl.col("game_id") + 10**6, game_date=pl.lit(day))
    # Player 11 always starts, but tonight he is out.
    news = tonight.News(known=True, out=frozenset({"player 11"}))
    coming = tonight.expected_box(box, slate, day, news)
    ours = dict(starters.chances(box, coming).select("player_id", "start").iter_rows())
    assert len(ours) == coming.height == 47
    assert min(ours[player] for player in (12, 13, 14, 15)) > 0.9
    assert max(ours[player] for player in (26, 27, 28)) < 0.1

    # A five named by the team is certain. One that is only expected counts for half.
    five = frozenset(f"player 1{slot}" for slot in (4, 5, 6, 7, 8))
    for known in (True, False):
        told = tonight.News(True, news.out, starters=five, confirmed=five if known else frozenset())
        found = tonight.start_chances(box, coming, told)
        chances = {row[0]: row[1:] for row in found.drop("game_id").iter_rows()}
        assert chances[16] == (known, 1.0 if known else pytest.approx(0.5 + ours[16] / 2))
        assert chances[12] == (known, 0.0 if known else pytest.approx(ours[12] / 2))
        assert chances[22] == (False, pytest.approx(ours[22]))


def test_a_likely_starter_is_weighed_between_both_roles(built):
    before = built.players.filter(pl.col("game_date") < pl.col("game_date").max())
    model = players.train(before, Recipe(main=Blend((Trees(rounds=60),), 0.3)))
    rows = built.players.filter(pl.col("game_date") == pl.col("game_date").max())
    sure = tonight.predict(model, rows.with_columns(as_listed=pl.lit(1.0)))
    never = tonight.predict(model, rows.with_columns(as_listed=pl.lit(0.0)))
    half = tonight.predict(model, rows.with_columns(as_listed=pl.lit(0.5)))
    np.testing.assert_allclose(sure["pts"], model.predict(rows)["pts"])
    np.testing.assert_allclose(half["minutes"], (sure["minutes"] + never["minutes"]) / 2)
    assert (sure["minutes"] != never["minutes"]).any()


@pytest.mark.parametrize(
    ("first", "second"),
    [("Luka Dončić", "Luka Doncic"), ("Tim Hardaway Jr.", "Tim Hardaway"),
     ("De'Aaron Fox", "DeAaron Fox"), ("Shai Gilgeous-Alexander", "Shai Gilgeous Alexander"),
     ("P.J. Washington", "PJ Washington")],
)  # fmt: skip
def test_names_match_across_sources(first, second):
    assert tonight.plain_name(first) == tonight.plain_name(second)


def test_features_contain_no_odds(built):
    allowed = {"x_", "t_", "ou"}
    names = [c for c in built.games.columns if c[:2] in allowed] + players.feature_names(
        built.players
    )
    assert not [
        n for n in names if any(w in n for w in ("odds", "price", "book", "line", "spread_"))
    ]
    assert set(STATS) == {"pts", "reb", "ast", "fg3m"}


def test_chance_of_a_double_double_matches_a_simulation():
    random, spread = np.random.default_rng(5), Spread(1.3, 0.02)
    means, minutes = np.array([18.0, 10.5, 6.0]), np.array([0.6, 0.9, 1.1, 1.4])
    chances = chance_of_tens(
        [np.array([mean]) for mean in means], [spread] * 3, minutes[None, :]
    )  # fmt: skip
    played = means * minutes[random.integers(4, size=200_000)][:, None]
    size = played**2 / (spread.variance(played) - played)
    tens = (random.negative_binomial(size, size / (size + played)) >= 10).sum(axis=1)
    assert chances[2][0] == pytest.approx((tens >= 2).mean(), abs=0.005)
    assert chances[3][0] == pytest.approx((tens == 3).mean(), abs=0.005)


def test_many_deflections_raise_the_steals_forecast():
    day = date(2026, 12, 27)
    box = pl.DataFrame(
        {
            "game_id": [1, 1, 2, 2, 3, 3], "player_id": [7, 8] * 3, "minutes": [30] * 6,
            "game_date": [d for back in (4, 2, 0) for d in [day - timedelta(days=back)] * 2],
            "stl": [1, 1, 1, 1, 9, 9],
        }
    )  # fmt: skip
    counted = box.select("game_id", "player_id", deflections=pl.Series([4.0, 0, 4, 0, 90, 90]))
    known = recent_deflections(box, counted, day)
    tonight = pl.DataFrame({"player_id": [7, 8, 9]}).join(known, on="player_id", how="left")
    # Games of the day itself do not count, and two deflections stand for one steal.
    assert tonight["shown_steals"][0] == pytest.approx(2 / 30 * tonight["shown_minutes"][0])
    factor = steals_factor(tonight.fill_null(0.0), np.full(3, 1.0), np.full(3, 30.0))
    assert factor[0] > 1.05 and factor[1] < 0.95 and factor[2] == 1


def test_combined_columns_count_what_happened():
    box = pl.DataFrame(
        {"pts": [22, 9], "reb": [11, 9], "ast": [10, 9], "stl": [2, 1], "blk": [1, 0]}
    )
    counted = with_combos(box)
    assert counted.select("stl_blk", "dd", "td").rows() == [(3, 1, 1), (1, 0, 0)]


def test_the_network_has_its_say(built):
    trees, rows = (Trees(rounds=40),), built.players.tail(200)
    without, mixed = (
        players.train(built.players, Recipe(main=Blend(trees, 0.3, network_share=share)))
        for share in (0.0, 0.25)
    )
    assert without.network is None and mixed.network is not None
    before, after = without.predict(rows), mixed.predict(rows)
    factor = mixed.network.corrections(rows.select(mixed.features).to_numpy())[1]["pts"]
    # Both also start from their own minutes.
    per_minute = 0.75 * before["pts"] / before["minutes"] + 0.25 * rows["x_pts_rate"] * factor
    assert after["pts"] == pytest.approx((per_minute * after["minutes"]).to_numpy(), rel=1e-6)
    # The network leaves steals alone, apart from the minutes they start from.
    steals = before["stl"] / before["minutes"] * after["minutes"]
    assert after["stl"] == pytest.approx(steals)


def test_small_stats_can_be_left_out(built):
    model = players.train(
        built.players, Recipe(main=Blend((Trees(rounds=40),), 0.3)), targets=STATS
    )
    assert "stl" not in model.stats and "stl_blk" not in model.spreads
    assert set(STATS) <= set(model.predict(built.players.tail(5)))


def test_a_sudden_change_in_scoring_is_noticed_the_next_day(data):
    box, shots, schedule = data
    days = box["game_date"].unique().sort()
    more = pl.when(pl.col("game_date") == days[-2]).then(30).otherwise(0)
    higher = box.with_columns(pl.col("team_score", "opponent_score") + more)
    before, after = (
        games.build(build(each, shots, schedule))
        .unique("game_date")
        .sort("game_date")["league_surprise"]
        .to_numpy()
        for each in (box, higher)
    )
    assert np.allclose(before[:-1], after[:-1])
    assert after[-1] > before[-1] + 1
