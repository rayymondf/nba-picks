"""Live games: the scores, the predictions that follow them, and when to ask for them."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_model import DAYS, START, league, save

from nba_picks import collect
from nba_picks.config import Settings
from nba_picks.model import tonight
from nba_picks.model.live import Outlook, final_numbers, minutes_to_come, outlook
from nba_picks.service import pace, schedule
from nba_picks.service.api import create_app
from nba_picks.service.live import Live
from nba_picks.service.scoreboard import FEED, OVER, PATIENCE, Scoreboard, read_clock

DAY = START + timedelta(days=2 * DAYS)
BEFORE = Outlook(margin=4.0, total=230.0, home_wins=0.62)


@pytest.fixture(scope="module")
def forecast(tmp_path_factory):
    folder = tmp_path_factory.mktemp("live")
    save(folder, league(), DAY)
    return tonight.forecast(folder, [2026], DAY, tonight.News(known=True))


def test_the_prediction_starts_where_it_was_and_ends_at_the_score():
    start = outlook(BEFORE, 0, 0, 48)
    assert start.margin == pytest.approx(4, abs=0.3)
    assert start.total == pytest.approx(230, abs=2)
    assert start.home_wins == pytest.approx(0.62, abs=0.03)
    end = outlook(BEFORE, 90, 110, 0)
    assert (end.margin, round(end.total)) == (-20, 201)
    assert end.home_wins < 0.001


def test_a_lead_means_more_the_later_it_is():
    chances = [outlook(BEFORE, 60, 50, left).home_wins for left in (36, 24, 12, 3)]
    assert chances == sorted(chances)
    assert chances[0] < 0.9 < chances[-1]
    assert outlook(BEFORE, 60, 50, 24).home_wins > outlook(BEFORE, 50, 60, 24).home_wins


def test_a_hot_start_is_mostly_luck():
    usual = {"minutes": 32.0, "pts": 16.0}
    hot = final_numbers(usual, {"minutes": 8, "pts": 14}, margin=0, left=36)
    assert 26 < hot["pts"] < 28  # not 14 a quarter
    assert final_numbers(usual, {"minutes": 33, "pts": 21}, 5, left=0)["pts"] == 21


def test_blowouts_and_foul_trouble_cost_a_starter_minutes():
    normal = minutes_to_come(34, 26, 2, margin=2, left=12)
    assert minutes_to_come(34, 26, 2, margin=28, left=12) < normal - 2
    assert minutes_to_come(34, 26, 5, margin=2, left=12) < normal - 0.5
    assert minutes_to_come(14, 9, 1, 28, 12) > minutes_to_come(14, 9, 1, 2, 12)
    assert minutes_to_come(40, 45, 0, 0, left=2) <= 2


@pytest.mark.parametrize(
    ("period", "clock", "left", "words"),
    [
        ("Q2", "9:11", 24 + 9 + 11 / 60, "2nd quarter, 9:11 left"),
        ("Q4", "0:35.2", 35.2 / 60, "4th quarter, 0:35.2 left"),
        ("Q4", "35.2", 35.2 / 60, "4th quarter, 35.2 left"),
        ("Q1", "0:00", 36, "End of the 1st quarter"),
        ("Q2", "0:00", 24, "Halftime"),
        ("Halftime", None, 24, "Halftime"),
        ("OT", "3:30", 3.5, "Overtime, 3:30 left"),
        ("2OT", "1:00", 1, "Overtime, 1:00 left"),
        (None, None, None, ""),
        ("Q3", "soon", None, ""),
    ],
)
def test_the_clock(period, clock, left, words):
    found = read_clock(period, clock)
    assert found == (left if left is None else pytest.approx(left), words)


def score(card, status="in_progress", home=60, away=50, period="Q3", clock="6:00"):
    return {
        "id": "77", "home_team": card.home_name, "away_team": card.away_name,
        "commence_time": card.start.isoformat().replace("+00:00", "Z"), "status": status,
        "home_score": home, "away_score": away, "period": period, "clock": clock,
    }  # fmt: skip


def stats(card, points):
    return {
        "stats": [{"player_name": "", "stat_type": "race_to_20", "stat_value": 1.0}]
        + [
            {"player_name": each.player_name, "stat_type": kind,
             "stat_value": points if kind == "points" else 5}
            for each in card.players for kind in FEED
        ]
    }  # fmt: skip


@pytest.fixture
def board(tmp_path, forecast):
    made = Scoreboard(tmp_path)
    made.remember(forecast, datetime(2000, 1, 1, tzinfo=UTC))
    return made


def test_a_game_from_tip_off_to_the_end(board, forecast, tmp_path):
    first = board.cards[0]
    later = first.start + timedelta(hours=1)
    assert board.playing(later)
    assert not board.playing(first.start - timedelta(minutes=1))
    before = board.view()[0]
    assert (before["status"], before["now"]) == ("upcoming", None)

    board.update([{"status": None}, score(first)], later)  # one odd row does no harm
    card = board.cards[0]
    assert (card.status, card.left, card.quarters, card.wants_numbers) == ("live", 18, 2, True)
    assert board.update_players(card.game_id, stats(card, 9))
    assert not board.cards[0].wants_numbers
    shown = board.view()[0]
    assert shown["now"]["home_wins"] > shown["before"]["home_wins"]
    player = shown["players"][0]
    assert player["now"]["pts"] == 9
    assert player["final"]["pts"] > 9

    # The prediction from before the game stays, also after starting the app again.
    board.remember(forecast, later)
    again = Scoreboard(tmp_path)
    assert again.cards == board.cards
    assert again.cards[0].status == "live"

    people = len(card.players)
    board.update([score(card, "final", 5 * people, 4 * people)], later)
    assert board.is_over("77", first.start, later)
    assert board.playing(later)  # the final numbers are still to come
    assert not board.update_players(card.game_id, stats(card, 3))
    assert board.update_players(card.game_id, stats(card, 9))
    done = board.view()[0]
    assert (done["quarters_read"], done["home_score"], done["now"]) == (OVER, 5 * people, None)
    assert "final" not in done["players"][0]


def test_numbers_that_never_add_up_are_not_asked_for_all_night(board):
    card = board.cards[0]
    board.update([score(card, "final")], card.start)
    tries = [board.update_players(card.game_id, stats(card, 1)) for _ in range(PATIENCE + 1)]
    assert tries == [False] * PATIENCE + [True]


def test_old_games_make_room(board, forecast):
    assert board.cards
    board.remember(forecast.__class__(**{**vars(forecast), "schedule": forecast.schedule.clear()}),
                   board.cards[0].start + timedelta(days=2))  # fmt: skip
    assert board.cards == []


def test_scores_cost_one_request_and_one_more_per_quarter(board):
    class Feed:
        asked = 0

        def scores(self):
            self.asked += 1
            return [score(board.cards[0])]

        def result(self, event):
            assert event == "77"
            self.asked += 1
            return stats(board.cards[0], 9)

    feed = Feed()
    collect.collect_scores(feed, board, board.cards[0].start)
    collect.collect_scores(feed, board, board.cards[0].start)
    assert feed.asked == 3
    feed.scores = lambda: "nonsense"
    collect.collect_scores(feed, board, board.cards[0].start)
    assert board.cards[0].status == "live"


def test_the_screen_gets_live_games(tmp_path, forecast):
    live = Live(Settings(data_dir=tmp_path, _env_file=None))
    live.scores.remember(forecast, datetime(2000, 1, 1, tzinfo=UTC))
    card = live.scores.cards[0]
    live.scores.update([score(card)], card.start)
    web = TestClient(create_app(live), base_url="http://localhost")
    assert web.get("/api/status").json()["games_on"] == 1
    assert web.get("/api/scoreboard").json()[0]["clock"] == "3rd quarter, 6:00 left"


NOON = datetime(2026, 12, 28, 17, tzinfo=UTC)  # in Toronto


def test_prices_come_faster_as_a_game_gets_closer():
    def gaps(left):
        cases = [8], [4], [0.9], [-1, 0.9], [-1], []
        return [
            pace.between_prices(NOON, [NOON + timedelta(hours=each) for each in hours], left)
            for hours in cases
        ]

    assert gaps(left=500) == [5, 3, 2, 2, 10, 3]
    assert gaps(left=4000) == [5, 2, 1, 1, 10, 3]


def test_night_prices_come_every_ten_minutes_unless_requests_run_short():
    night = datetime(2026, 12, 28, 7, tzinfo=UTC)
    assert pace.at_night(night, 4900) == 10
    assert pace.at_night(night, 2 * pace.needed(night) - 1) == 60


def test_live_scores_give_way_when_requests_run_short():
    needed = pace.needed(NOON)  # until 7 PM
    assert needed == 7 * pace.PER_HOUR
    assert pace.between_scores(NOON, needed, close_finish=False) == 2
    assert pace.between_scores(NOON, needed, close_finish=True) == 1
    assert pace.between_scores(NOON, needed - 1, close_finish=True) == 5
    assert pace.between_scores(NOON, 4000, close_finish=False) == 1


def test_scores_and_prices_are_looked_at_every_minute(tmp_path):
    settings = Settings(data_dir=tmp_path, propline_api_key="x", _env_file=None)
    timetable = schedule.build(settings, Live(settings), None)
    seven = datetime(2026, 12, 28, 0, 0, 30, tzinfo=UTC)
    for name in (schedule.PRICES, schedule.SCORES):
        job = next(each for each in timetable.get_jobs() if each.id == name)
        first = job.trigger.get_next_fire_time(None, seven)
        assert first - seven == timedelta(seconds=30)
        assert job.trigger.get_next_fire_time(first, first) - first == timedelta(minutes=1)
