from datetime import date, timedelta

import httpx
import polars as pl
import pytest

from nba_picks.collect import collect_details
from nba_picks.stats import details, quality, tables
from nba_picks.stats.hoopr import current_season, has_news, raw_path

TODAY = date(2026, 12, 26)


def raw_box(home_points=(60, 40), home_minutes=(120, 120)):
    rows = []
    for team, opponent, side, score, points, minutes in [
        (1, 2, "home", 100, home_points, home_minutes),
        (2, 1, "away", 90, (45, 45), (120, 120)),
    ]:
        for index, (pts, mins) in enumerate(zip(points, minutes, strict=True)):
            rows.append(
                {
                    "game_id": 10,
                    "season": 2027,
                    "season_type": 2,
                    "game_date": date(2026, 12, 1),
                    "athlete_id": team * 10 + index,
                    "athlete_display_name": f"P{team}{index}",
                    "athlete_position_abbreviation": "G",
                    "team_id": team,
                    "team_abbreviation": f"T{team}",
                    "opponent_team_id": opponent,
                    "opponent_team_abbreviation": f"T{opponent}",
                    "home_away": side,
                    "starter": True,
                    "did_not_play": False,
                    "reason": None,
                    "minutes": mins,
                    "team_score": score,
                    "opponent_team_score": 190 - score,
                    "points": pts,
                    "plus_minus": "+10" if side == "home" else "-10",
                    **{
                        name: 1
                        for name in [
                            "field_goals_made",
                            "field_goals_attempted",
                            "three_point_field_goals_made",
                            "three_point_field_goals_attempted",
                            "free_throws_made",
                            "free_throws_attempted",
                            "offensive_rebounds",
                            "defensive_rebounds",
                            "rebounds",
                            "assists",
                            "steals",
                            "blocks",
                            "turnovers",
                            "fouls",
                        ]
                    },
                }
            )
    return pl.LazyFrame(rows)


def raw_plays(**changes):
    play = {
        "game_id": 10,
        "season": 2027,
        "season_type": 2,
        "game_date": date(2026, 12, 1),
        "shooter_player_id": 10.0,
        "team_id": 1.0,
        "home_team_id": 1,
        "away_team_id": 2,
        "period": 1,
        "shot_distance": 2.0,
        "points_attempted": 2,
        "is_field_goal": True,
        "is_made_shot": True,
        "is_assisted": True,
        "assist_player_id": 11.0,
        "shot_family": "layup",
        "is_driving": True,
        "is_pullup": False,
        "is_transition": False,
        "is_garbage_time": False,
        "is_end_period_heave": False,
        "text": "makes layup",
        "score_value": 2,
        "coordinate_x": 40.0,
        "coordinate_y": 0.0,
    }
    return pl.LazyFrame([{**play, **changes}])


def test_seasons_are_named_after_the_year_they_end():
    assert current_season(date(2026, 12, 26)) == 2027
    assert current_season(date(2027, 4, 1)) == 2027
    assert current_season(date(2026, 8, 1)) == 2026


def test_teams_that_add_up_are_complete():
    assert tables.build_player_games(raw_box()).get_column("complete").all()


@pytest.mark.parametrize(
    "gap", [{"home_points": (60, 30)}, {"home_minutes": (120, 105)}], ids=["points", "minutes"]
)
def test_only_the_team_with_a_missing_player_is_flagged(gap):
    games = tables.build_player_games(raw_box(**gap))
    flagged = games.filter(~pl.col("complete")).get_column("team_id").unique().to_list()
    assert flagged == [1]


def test_overtime_minutes_are_complete():
    games = tables.build_player_games(raw_box(home_minutes=(133, 132)))
    assert games.get_column("complete").all()


def test_all_star_teams_are_left_out():
    raw = raw_box().with_columns(team_id=pl.lit(132374))
    assert tables.build_player_games(raw).is_empty()


@pytest.mark.parametrize(
    ("distance", "points", "zone"),
    [(2.0, 2, "rim"), (10.0, 2, "paint_short"), (18.0, 2, "mid"), (24.0, 3, "three")],
)
def test_shot_zones(distance, points, zone):
    shots = tables.build_shots(raw_plays(shot_distance=distance, points_attempted=points))
    assert shots.item(0, "zone") == zone


def test_the_defence_is_the_other_team():
    assert tables.build_shots(raw_plays()).item(0, "defense_id") == 2
    assert tables.build_shots(raw_plays(team_id=2.0)).item(0, "defense_id") == 1


def test_a_missing_game_fails_the_checks():
    schedule = pl.DataFrame(
        {"game_id": [10, 11], "game_date": [date(2026, 12, 1)] * 2, "completed": [True, True]}
    )
    season = {
        "player_games": tables.build_player_games(raw_box()),
        "shots": tables.build_shots(raw_plays()),
        "schedule": schedule,
    }
    failed = {c.name for c in quality.check_season(season, TODAY) if not c.passed}
    assert "box scores for finished games" in failed
    assert "shots for finished games" in failed


@pytest.mark.parametrize(
    ("shot", "expected"),
    [
        ({"is_made_shot": True, "score_value": 3}, True),
        ({"text": "misses 26-foot three point jumper"}, True),
        ({"text": "misses 23-foot two point shot", "shot_distance": 23.6}, False),
        ({"text": "misses 27-foot step back jumpshot", "shot_distance": 27.0}, True),
        ({"text": "misses 22-foot jumper", "shot_distance": 22.0, "coordinate_y": -22.0}, True),
        ({"text": "misses 22-foot jumper", "shot_distance": 22.0, "coordinate_x": 20.0}, False),
    ],
    ids=["made", "text says three", "text says two", "deep", "corner", "long two"],
)
def test_threes_in_files_that_do_not_label_them(shot, expected):
    miss = {"points_attempted": None, "is_made_shot": False, "score_value": 0}
    plays = raw_plays(**{**miss, **shot}).with_columns(pl.col("points_attempted").cast(pl.Int32))
    assert tables.build_shots(plays).item(0, "is_three") is expected


def test_new_box_scores_are_noticed_by_their_label(tmp_path):
    server = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, headers={"etag": "b"}))
    )
    assert has_news(server, tmp_path, 2026)  # nothing fetched yet
    saved = raw_path(tmp_path, "schedule", 2026).with_suffix(".json")
    saved.parent.mkdir(parents=True)
    saved.write_text('{"etag": "a"}')
    assert has_news(server, tmp_path, 2026)
    saved.write_text('{"etag": "b"}')
    assert not has_news(server, tmp_path, 2026)


def test_player_details_are_added_once_for_the_newest_games(tmp_path):
    days = {1: date(2026, 12, 1), 2: date(2026, 12, 20), 3: date(2026, 12, 21)}
    schedule = pl.DataFrame(
        {"game_id": list(days), "home_name": "LA Clippers", "away_name": "Denver Nuggets"}
    )
    box = pl.DataFrame({"game_id": list(days), "game_date": list(days.values())}).with_columns(
        player_id=pl.lit(7), player_name=pl.lit("Luka Dončić")
    )
    tables.save_season(tmp_path, 2027, {"schedule": schedule, "player_games": box})

    class Feed:
        asked = []

        def finished(self, first, last):
            self.asked.append((first, last))
            return [
                # 10:30 PM in Los Angeles is already the next day in UTC.
                {"id": game, "status": "final", "home_team": "Los Angeles Clippers",
                 "commence_time": f"{day + timedelta(days=1)}T03:30:00Z"}
                for game, day in days.items()
            ]  # fmt: skip

        def result(self, event):
            self.asked.append(event)
            rows = [("deflections", 4), ("points", 20), ("passes", 31)]
            if event == "2":
                rows = rows[1:]  # not counted yet
            return {
                "stats": [
                    {"player_name": "Luka Doncic", "stat_type": name, "stat_value": value}
                    for name, value in rows
                ]
            }

    feed = Feed()
    assert collect_details(feed, tmp_path, 2027, most=2) == 1
    assert feed.asked == [(date(2026, 11, 22), date(2026, 12, 22)), "3", "2"]
    row = details.read(tmp_path, 2027).row(0, named=True)
    assert (row["game_id"], row["player_id"], row["deflections"], row["passes"]) == (3, 7, 4, 31)
    assert details.missing(tmp_path, 2027)["game_id"].to_list() == [2, 1]
    assert collect_details(feed, tmp_path, 2027, most=-5) == 0
