from collections import Counter
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta

import polars as pl
import pytest
from fastapi.testclient import TestClient as AnyClient
from test_database import quote
from test_model import DAYS, START, league, save

from nba_picks import daily
from nba_picks.config import Settings
from nba_picks.model import tonight
from nba_picks.model.features import with_combos
from nba_picks.odds.models import Market, Side
from nba_picks.rating.board import read_board
from nba_picks.rating.both import find_other_side, find_pairs
from nba_picks.rating.judge import Bet, Factor, Judgment
from nba_picks.rating.picks import Pick, rate_board
from nba_picks.rating.score import Offer, rate
from nba_picks.service import api
from nba_picks.service.api import create_app, newest
from nba_picks.service.explore import Jobs
from nba_picks.service.live import Live, Snapshot
from nba_picks.service.phone import Phone
from nba_picks.storage import database
from nba_picks.tracking.diary import Placed, diary, settle_placed
from nba_picks.tracking.diary import add as add_placed
from nba_picks.tracking.forecasts import grade_forecasts, log_forecasts, morning
from nba_picks.tracking.grade import closing, grade, settle
from nba_picks.tracking.log import found, log_picks, place
from nba_picks.tracking.pairs import (
    earned,
    grade_pairs,
    look_again,
    pair_days,
    pair_record,
    save_pairs,
    taken,
)
from nba_picks.tracking.record import (
    best_of_each,
    distinct,
    every_day,
    every_pick,
    load,
    report,
    rules_on_trial,
    summarise,
)  # fmt: skip
from nba_picks.tracking.tonight import Finals, final_box


def TestClient(app, **options):  # noqa: N802
    return AnyClient(app, base_url="http://127.0.0.1:8321", **options)


DAY = START + timedelta(days=2 * DAYS)
NOW = datetime(DAY.year, DAY.month, DAY.day, 20, tzinfo=UTC)
TIP = NOW + timedelta(hours=3)


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tracking")
    save(folder, league(), DAY)
    return folder


@pytest.fixture(scope="module")
def forecast(folder):
    return tonight.forecast(folder, [2026], DAY, tonight.News(known=True))


def offer_star(connection, forecast, over=100, under=-120, line=20.5, now=NOW):
    """Two books quote a team's best scorer, at a line he should beat."""
    star = forecast.players.sort("expected_pts", descending=True).row(0, named=True)
    game = forecast.schedule.filter(pl.col("game_id") == star["game_id"]).row(0, named=True)
    rows = [
        quote(event_id="1", home_team=game["home_name"], away_team=game["away_name"], book=book,
              player=star["player_name"], side=side, line=line, american=price, seen_at=now,
              commence_time=TIP)
        for book in ("fanduel", "betmgm")
        for side, price in ((Side.OVER, over), (Side.UNDER, under))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), now)
    return star


def log_day(connection, forecast, now=NOW):
    board = read_board(connection, forecast, now)
    rated = rate_board(forecast, board)
    every = [pick for picks in rated.values() for pick in picks]
    return board, rated, log_picks(connection, DAY.isoformat(), board, every, now)


def tracked(connection, columns):
    return connection.execute(f"SELECT {columns} FROM picks ORDER BY id").fetchall()


def pass_easily(monkeypatch):
    """The two books of `offer_star` agree, so only our own chance can make a bet look good."""
    easy = {"OUR_SAY": 1.0, "MAX_CHANCE": 1.0, "MAX_MARKET_GAP": 1.0, "MIN_OTHERS": 1}
    for name, value in easy.items():
        monkeypatch.setattr(f"nba_picks.rating.score.{name}", value)


def test_a_pick_is_logged_once_and_its_terms_never_change(connection, forecast, monkeypatch):
    pass_easily(monkeypatch)
    offer_star(connection, forecast)
    _, rated, saved = log_day(connection, forecast)
    passing = sum(pick.rating.tracked for picks in rated.values() for pick in picks)
    assert saved == passing > 0
    first = tracked(connection, "made_at, price, line, chance")
    later = NOW + timedelta(minutes=3)
    offer_star(connection, forecast, over=130, line=19.5, now=later)
    assert log_day(connection, forecast, later)[2] == 0
    assert tracked(connection, "made_at, price, line, chance") == first


def pick(**changes):
    values = {"market": "player_points", "side": "over", "line": 20.5, "player_id": 11}
    return {**values, **changes}


BOX = pl.DataFrame(
    {
        "game_id": [1, 1, 1], "player_id": [11, 12, 21], "minutes": [30.0, 0.0, 30.0],
        "pts": [24, 0, 10], "reb": [6, 0, 4], "ast": [5, 0, 3], "fg3m": [2, 0, 1],
        "stl": [2, 0, 0], "blk": [1, 0, 0], "tov": [3, 0, 1],
        "is_home": [True, True, False],
        "team_score": [110, 110, 104], "opponent_score": [104, 104, 110],
    }
)  # fmt: skip


@pytest.mark.parametrize(
    ("bet", "expected"),
    [
        (pick(), (24, "won")),
        (pick(side="under"), (24, "lost")),
        (pick(line=24.0), (24, "tie")),
        (pick(player_id=12), (None, "void")),
        (pick(player_id=99), (None, "void")),
        (pick(market="totals", line=213.5), (214, "won")),
        (pick(market="home_total", line=109.5), (110, "won")),
        (pick(market="away_total", line=109.5), (104, "lost")),
        (pick(market="player_steals", line=1.5), (2, "won")),
        (pick(market="player_blocks_steals", line=3.0), (3, "tie")),
        (pick(market="player_double_double", side="under", line=0.5), (0, "won")),
        (pick(market="h2h", side="away", line=None), (6, "lost")),
        (pick(market="h2h", side="home", line=None), (6, "won")),
        (pick(market="spreads", side="home", line=-5.5), (6, "won")),
        (pick(market="spreads", side="home", line=-6.0), (6, "tie")),
        (pick(market="spreads", side="away", line=5.5), (6, "lost")),
        (pick(market="spreads", side="away", line=6.5), (6, "won")),
    ],
)
def test_settling(bet, expected):
    assert settle(bet, with_combos(BOX)) == expected


def at_close(connection):
    return closing(
        connection,
        {"commence_time": database.stamp(TIP), "source": "propline", "region": "ON",
         "event_id": "7", "book": "fanduel", "market": "player_points", "side": "over",
         "feed_player": "Jayson Tatum", "line": 27.5},
    )  # fmt: skip


def poll(connection, now, **changes):
    rows = [quote(seen_at=now, commence_time=TIP, side=side, **changes) for side in
            (Side.OVER, Side.UNDER)]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), now)


def test_closing_price_is_the_last_one_before_tip_off(connection):
    poll(connection, TIP - timedelta(minutes=60), american=-150)
    poll(connection, TIP - timedelta(minutes=2), american=-110, line=28.5)
    poll(connection, TIP + timedelta(minutes=5), american=300)
    line, price, chance = at_close(connection)
    assert (line, round(price, 2), chance) == (28.5, 1.91, pytest.approx(0.5))


def test_the_moved_line_closes_before_tip_off_too(connection):
    poll(connection, TIP - timedelta(minutes=2), extra=True)
    poll(connection, TIP + timedelta(minutes=40), extra=True, american=900)
    assert at_close(connection)[:2] == (27.5, pytest.approx(1 + 100 / 115))


def test_an_old_price_is_not_a_closing_price(connection):
    poll(connection, TIP - timedelta(minutes=60))
    assert at_close(connection) == (None, None, None)


def finished(star, forecast):
    """The box score of the star's game, in which they scored 24."""
    return BOX.with_columns(
        game_id=pl.lit(star["game_id"]),
        player_id=pl.when(pl.col("player_id") == 11)
        .then(pl.lit(star["player_id"]))
        .otherwise(pl.col("player_id")),
    )


def test_grading_waits_for_the_box_score(connection, forecast, monkeypatch):
    pass_easily(monkeypatch)
    star = offer_star(connection, forecast)
    log_day(connection, forecast)
    assert grade(connection, BOX, NOW) == 0
    done = finished(star, forecast)
    assert grade(connection, done, NOW) > 0
    assert grade(connection, done, NOW) == 0
    assert set(tracked(connection, "actual")) == {(24.0,)}
    records = report(connection)
    assert records["All recommended picks"].picks == 1  # two books, one bet
    assert records["fanduel"].picks == records["betmgm"].picks == 1
    assert "too early" in records["All recommended picks"].verdict
    assert (records["Overs"].won, records["Unders"].picks) == (1, 0)
    late, early = (records[name].picks for name in records if name.startswith("Picked"))
    assert (late, early) == (0, 1)
    [day] = every_day(connection)
    [pick] = every_pick(connection, day["day"])
    assert (pick["result"], pick["actual"]) == ("won", 24.0)
    assert (day["picks"], day["won"], day["lost"], day["waiting"]) == (1, 1, 0, 0)
    assert day["profit"] == pytest.approx(pick["price"] - 1)
    assert (day["expected_wins"], day["current"]) == (pytest.approx(pick["chance"]), True)
    assert every_pick(connection, "1999-01-01") == []


def test_a_bet_one_rule_held_back_is_followed_apart(connection, forecast, monkeypatch):
    pass_easily(monkeypatch)
    monkeypatch.setattr("nba_picks.rating.score.MIN_OTHERS", 2)
    offer_star(connection, forecast)
    assert log_day(connection, forecast)[2] == 0
    [(rule, record)] = rules_on_trial(connection).items()
    assert (rule, record.picks, record.waiting) == ("Two other sportsbooks", 1, 1)
    assert load(connection).is_empty()
    assert report(connection)["All recommended picks"].picks == 0
    assert every_day(connection) == []


def test_a_night_lists_the_picks_of_the_version_last_in_use(connection, forecast, monkeypatch):
    pass_easily(monkeypatch)
    offer_star(connection, forecast)
    monkeypatch.setattr("nba_picks.tracking.log.VERSION", "older")
    log_day(connection, forecast)
    monkeypatch.setattr("nba_picks.tracking.log.VERSION", "newer")
    log_day(connection, forecast)
    connection.execute("UPDATE picks SET label = version")
    connection.execute("UPDATE picks SET made_at = '2020' WHERE version = 'older'")
    [day] = every_day(connection)
    assert (day["picks"], day["waiting"], day["profit"]) == (1, 1, 0)
    assert [pick["label"] for pick in every_pick(connection, day["day"])] == ["newer"]


def night(star, points=30, status="final", missing=()):
    """What the price feed says about the star's game, which his team won 100 to 90."""
    line = {"minutes": 35, "points": points, "rebounds": 5, "assists": 5, "threes": 2,
            "steals": 1, "blocks": 0, "turnovers": 2}  # fmt: skip
    people = {star["player_name"]: line, "Somebody Else": line | {"points": 190 - points}}
    return {"status": status, "home_score": 100, "away_score": 90, "stats": [
        {"player_name": name, "stat_type": stat, "stat_value": float(value)}
        for name, stats in people.items() if name not in missing
        for stat, value in stats.items()
    ]}  # fmt: skip


class Feed:
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), 0

    def result(self, event_id):
        self.asked += 1
        return self.replies.pop(0)


def test_picks_are_settled_the_same_night_and_corrected_in_the_morning(
    connection, forecast, monkeypatch, tmp_path
):
    pass_easily(monkeypatch)
    star = offer_star(connection, forecast)
    log_day(connection, forecast)
    feed = Feed(night(star, status="in_progress"), night(star))
    finals = Finals(feed, tmp_path)
    assert finals.check(connection, TIP + timedelta(hours=1)) == 0
    assert feed.asked == 0  # it cannot be over yet
    later = TIP + timedelta(hours=2, minutes=30)
    assert finals.check(connection, later) == 0
    assert finals.check(connection, later) == 1
    assert finals.check(connection, later) == 0
    assert feed.asked == 2
    assert set(tracked(connection, "actual, result")) == {(30.0, "won")}
    # The full box score says 24.
    assert grade(connection, finished(star, forecast), later + timedelta(hours=9)) == 0
    assert set(tracked(connection, "actual, result")) == {(24.0, "won")}


def save_star_pairs(connection, forecast, under=105, now=NOW):
    """FanDuel's over and BET99's under at 2.05, seen and saved."""
    star = offer_star(connection, forecast, over=105, under=under, now=now)
    connection.execute("UPDATE odds_quotes SET book = 'bet99' WHERE book = 'betmgm'")
    board = read_board(connection, forecast, now)
    names = {star["player_id"]: star["player_name"]}
    save = lambda: save_pairs(  # noqa: E731
        connection, DAY.isoformat(), board, find_pairs(board, now), names, now
    )
    return star, save(), save()


def test_a_pair_is_saved_looked_at_again_and_settled(connection, forecast, tmp_path):
    star, saved, more = save_star_pairs(connection, forecast)
    assert (saved, more) == (2, 0)  # each only once
    minutes = lambda count: NOW + timedelta(minutes=count)  # noqa: E731
    again = lambda count: look_again(  # noqa: E731
        connection, read_board(connection, forecast, minutes(count)), minutes(count)
    )
    assert again(4) == 0
    assert again(6) == 0  # the sportsbooks have not been asked since
    # Six minutes later BET99 pays less on the under, and its over is gone.
    rows = [
        quote(event_id="1", home_team=home, away_team=away, book=book, player=star["player_name"],
              side=side, line=20.5, american=price, seen_at=minutes(6), commence_time=TIP)
        for home, away in connection.execute("SELECT home_team, away_team FROM odds_quotes LIMIT 1")
        for book, side, price in (("fanduel", Side.OVER, 105), ("fanduel", Side.UNDER, 105),
                                  ("bet99", Side.UNDER, -110))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), minutes(6))
    assert again(6) == 2
    assert again(7) == 0
    mine = {"fanduel", "bet99"}
    [pair] = taken(connection, mine)  # one for each player and stat
    assert pair["state"] == "waiting" and pair["earned"] is None
    assert pair_days([pair])[0]["waiting"] == 1

    assert Finals(Feed(night(star)), tmp_path).check(connection, TIP + timedelta(hours=3)) == 1
    done = connection.execute("SELECT over_book, over_later, under_later, actual FROM pairs")
    assert sorted(done.fetchall()) == [
        ("bet99", None, 2.05, 30.0), ("fanduel", 2.05, 1 + 100 / 110, 30.0)
    ]  # fmt: skip
    [pair] = taken(connection, mine)
    assert pair["at_once"] == pytest.approx(0.025)
    # BET99 is second. Its price fell, so evening out costs more: 0.5 * 2.05 / 1.909 on it.
    if pair["over_book"] == "fanduel":  # BET99's under came second, at the lower price
        assert pair["earned"] == pytest.approx(0.5 * 2.05 - 0.5 - 0.5 * 2.05 / (1 + 100 / 110))
        assert pair["state"] == "lost"
    else:  # FanDuel's under was accepted, and BET99's over was gone
        assert pair["earned"] == pytest.approx(-0.5)
    record = pair_record([pair])
    assert record["All pairs"].settled == 1 and record["With BET99"].pairs == 1
    assert "Without BET99" not in record
    assert record["All pairs"].average_error is None  # one game says nothing about luck
    # The full box score corrects the number.
    assert grade_pairs(connection, finished(star, forecast), TIP + timedelta(hours=9)) == 0
    assert {row[0] for row in connection.execute("SELECT actual FROM pairs")} == {24.0}
    assert taken(connection, {"fanduel"}) == []


def test_what_a_pair_earned():
    pair = {
        "over_book": "fanduel", "over_line": 20.5, "over_price": 2.1, "over_later": 2.1,
        "under_book": "draftkings", "under_line": 20.5, "under_price": 2.0, "under_later": 2.0,
        "actual": 25.0,
    }  # fmt: skip
    sure = 1 / (1 / 2.1 + 1 / 2.0) - 1
    assert earned(pair) == pytest.approx(sure)
    assert earned(pair | {"actual": 10.0}) == pytest.approx(sure)
    assert earned(pair | {"actual": None}) == 0
    first = (1 / 2.1) / (1 / 2.1 + 1 / 2.0)
    gone = pair | {"under_later": None}  # only the over was placed
    assert earned(gone) == pytest.approx(first * 1.1)
    assert earned(gone | {"actual": 10.0}) == pytest.approx(-first)
    assert earned(gone, later=False) == pytest.approx(sure)
    both = pair | {"under_line": 22.5, "actual": 21.0}  # between the two lines both win
    assert earned(both) == pytest.approx(first * 1.1 + (1 - first))
    tie = pair | {"over_line": 20.0, "under_line": 20.0, "actual": 20.0}
    assert earned(tie) == pytest.approx(0)


def test_a_pair_nobody_looked_at_again_does_not_count(connection, forecast):
    star, *_ = save_star_pairs(connection, forecast)
    grade_pairs(connection, finished(star, forecast), TIP + timedelta(hours=9))
    [pair] = taken(connection, {"fanduel", "bet99"})
    assert (pair["state"], pair["earned"]) == ("unknown", None)
    assert pair_record([pair])["All pairs"].settled == 0


def test_no_pair_is_saved_right_before_the_game(connection, forecast):
    assert save_star_pairs(connection, forecast, now=TIP - timedelta(minutes=9))[1] == 0


def test_placed_bets_are_settled_the_same_night_and_never_stop_the_rest(
    connection, forecast, monkeypatch, tmp_path
):
    star = offer_star(connection, forecast)
    board = read_board(connection, forecast, NOW)
    every = [pick for picks in rate_board(forecast, board).values() for pick in picks]
    log_forecasts(connection, DAY.isoformat(), board, every, NOW)
    bet = Bet(star["game_id"], Market.POINTS, Side.OVER, 20.5, star["player_id"])
    placed = Placed(bet, "fanduel", "Star over 20.5 points", 2.0, 10, DAY.isoformat(), TIP, "1")
    add_placed(connection, [placed], NOW)
    later = TIP + timedelta(hours=2, minutes=30)
    with monkeypatch.context() as broken:
        broken.setattr("nba_picks.tracking.diary.settle", lambda *_: 1 / 0)
        assert Finals(Feed(night(star)), tmp_path).check(connection, later) == 1
    assert diary(connection)[0]["profit"] is None
    assert Finals(Feed(night(star)), tmp_path).check(connection, later) == 1
    assert diary(connection)[0]["profit"] == 10


def test_a_player_missing_tonight_waits_for_the_full_box_score(connection, forecast, monkeypatch):
    pass_easily(monkeypatch)
    star = offer_star(connection, forecast)
    log_day(connection, forecast)
    box = BOX.with_columns(game_id=pl.lit(star["game_id"]))
    assert grade(connection, box, NOW, early=True) == 0
    assert set(tracked(connection, "result")) == {(None,)}
    assert grade(connection, box, NOW) > 0
    assert set(tracked(connection, "result")) == {("void",)}


def test_a_result_must_add_up():
    star = {"player_name": "Al Star"}
    people = {"al star": 7}
    assert final_box(night(star, missing=("Somebody Else",)), 1, people) is None
    box = final_box(night(star), 1, people)
    assert box.select("player_id", "pts", "team_score").rows() == [(7, 30.0, 100)]


def table(rows):
    base = {"day": "d", "game_id": 1, "market": "player_points", "player_id": 1, "made_at": "a",
            "side": "over", "line": 20.5, "price": 2.0, "chance": 0.55, "result": "won",
            "closing_line": 20.5, "closing_price": 1.9, "closing_chance": 0.52,
            "score": 70, "value": 0.1}  # fmt: skip
    return pl.DataFrame([{**base, **row} for row in rows], infer_schema_length=None)


def test_record_adds_up():
    record = summarise(
        table(
            [
                {}, {"result": "lost", "closing_line": 21.5}, {"result": "void"},
                {"result": None, "closing_line": None, "closing_price": None,
                 "closing_chance": None},
                {"side": "under", "closing_line": 21.5, "result": "won", "price": 1.5},
            ]
        )
    )  # fmt: skip
    assert (record.picks, record.waiting, record.settled, record.won) == (5, 1, 3, 2)
    assert record.profit == pytest.approx(1 - 1 + 0.5)
    assert record.expected_wins == pytest.approx(1.65)
    # Better: same line at a better price (twice) and an over that rose. Worse: the under.
    assert record.beat_close == pytest.approx(3 / 4)
    assert record.closing_value == pytest.approx(0.52 * 2 - 1)


def test_the_same_bet_at_two_books_counts_once_at_the_better_price():
    rows = distinct(table([{"price": 1.8}, {"price": 1.9}, {"price": 2.5, "made_at": "b"}]))
    assert rows["price"].to_list() == [1.9]


def test_bets_on_one_player_count_as_one_test():
    rows = [
        {"game_id": game, "player_id": 10 * game + who, "market": market, "result": result}
        for game, result in enumerate(["won", "lost"] * 3)
        for who in (1, 2)
        for market in ("player_points", "player_assists", "player_rebounds")
    ]
    record = summarise(table(rows))
    assert (record.settled, record.tests, record.nights) == (36, 12, 1)
    assert not record.enough
    # Every bet on a game went the same way, so this is six results, not 36.
    assert record.roi_error == pytest.approx((1 / 5) ** 0.5)
    assert len(best_of_each(table(rows))) == 12


def test_empty_record(connection):
    assert load(connection).is_empty()
    assert report(connection)["All recommended picks"].roi is None


def test_no_picks_no_days(connection):
    assert every_day(connection) == []


def test_next_slate():
    schedule = pl.DataFrame(
        {"game_date": [date(2026, 12, 27), date(2026, 12, 28)], "tip_hour": [19.5, 19.0]}
    )
    eastern = lambda day, hour: datetime(2026, 12, day, hour, 0, tzinfo=UTC)  # noqa: E731
    assert daily.next_slate(schedule, eastern(27, 23)) == date(2026, 12, 27)  # 6 PM Eastern
    assert daily.next_slate(schedule, eastern(28, 1)) == date(2026, 12, 28)  # 8 PM Eastern
    assert daily.next_slate(schedule, eastern(30, 1)) is None


@pytest.fixture
def client(connection, forecast, folder):
    star = offer_star(connection, forecast)
    live = Live(Settings(data_dir=folder, _env_file=None))
    board = read_board(connection, forecast, NOW)
    live.snapshot = Snapshot(NOW, forecast, board, rate_board(forecast, board))
    live.problem = None
    return TestClient(create_app(live)), star


def test_service_shows_picks_and_games(client):
    web, star = client
    books = {book["key"]: book for book in web.get("/api/status").json()["books"]}
    assert books["fanduel"]["bets"] == 2
    assert books["bet365"]["typed_only"]
    page = web.get("/api/board/fanduel").json()
    assert page["rated"] == 2
    [bet] = page["bets"]  # the better side of the only line
    assert len(bet["recent"]) == 10
    every = web.get("/api/board/fanduel", params={"every": True}).json()["bets"]
    assert {each["side"] for each in every} <= {"over", "under"}
    assert all(each["rating"]["realistic"] >= -0.10 for each in every)
    assert web.get("/api/board/nowhere").status_code == 404
    names = [p["player_name"] for game in web.get("/api/games").json() for p in game["players"]]
    assert star["player_name"] in names
    assert "All recommended picks" in web.get("/api/record").json()
    assert web.get("/api/days").json() == []
    assert web.get("/api/day", params={"day": "2026-02-09"}).json() == []
    assert web.get("/api/day", params={"day": "x"}).status_code == 422
    assert web.get("/api/rules").json() == {}
    empty = web.get("/api/pairs", params={"books": "fanduel,bet99"}).json()
    assert empty == {"days": [], "record": {}}
    asked = {"day": "2026-02-09", "books": "fanduel"}
    assert web.get("/api/pairs/day", params=asked).json() == []
    assert web.get("/api/both").json()["pairs"] == []  # needs two sportsbooks


def test_service_shows_both_sides(connection, forecast, folder, monkeypatch):
    star = offer_star(connection, forecast, over=105, under=105)
    connection.execute("UPDATE odds_quotes SET book = 'bet99' WHERE book = 'betmgm'")
    live = Live(Settings(data_dir=folder, _env_file=None))
    board = read_board(connection, forecast, NOW)
    live.snapshot = Snapshot(NOW, forecast, board, rate_board(forecast, board))
    web = TestClient(create_app(live))
    assert web.get("/api/both").json()["pairs"] == []  # these prices are from long ago
    monkeypatch.setattr(api, "find_pairs", lambda board, _, *boost: find_pairs(board, NOW, *boost))
    pairs = web.get("/api/both").json()["pairs"]
    assert {(p["over"]["book"], p["under"]["book"]) for p in pairs} == {
        ("fanduel", "bet99"),
        ("bet99", "fanduel"),
    }
    [pair] = [each for each in pairs if each["under"]["book"] == "bet99"]
    more = web.get("/api/both", params={"boost": 0.5, "at": "fanduel"}).json()["pairs"]
    assert min(each["profit"] for each in more) > 0.1
    assert web.get("/api/both", params={"boost": 5, "at": "fanduel"}).status_code == 422
    his = {"player": star["player_id"]}
    assert len(web.get("/api/both", params=his).json()["pairs"]) == len(pairs)
    assert web.get("/api/both", params={"player": 1}).json()["pairs"] == []
    asked = {"books": "fanduel,draftkings"}
    assert web.get("/api/both", params=asked).json()["pairs"] == []
    page = web.get("/api/both").json()
    assert [(day["day"], day["priced"]) for day in page["days"]] == [(DAY.isoformat(), 1)]
    assert pair["day"] == DAY.isoformat() and pair["home_name"] and pair["over"]["main"]
    turn = api.turn_bonus_into_cash
    monkeypatch.setattr(api, "turn_bonus_into_cash", lambda board, _, at: turn(board, NOW, at))
    [cash] = web.get("/api/both", params={"bonus": True, "at": "fanduel"}).json()["pairs"]
    assert cash["kept"] == pytest.approx(1.05 * 1.05 / 2.05, abs=1e-5)
    assert pair["player_name"] == star["player_name"]
    assert pair["profit"] == pytest.approx(0.025)
    assert pair["over"]["ontario_price"] and not pair["over"]["far_above"]


def test_a_diary_of_bets_that_were_really_placed(connection, forecast, folder, monkeypatch):
    star = offer_star(connection, forecast, over=105, under=105)
    board = read_board(connection, forecast, NOW)
    live = Live(Settings(data_dir=folder, _env_file=None))
    live.snapshot = Snapshot(NOW, forecast, board, {})
    monkeypatch.setattr(
        api, "find_other_side", lambda board, _, *bet: find_other_side(board, NOW, *bet)
    )
    web = TestClient(create_app(live), headers={"X-App": "1"})
    over = {"book": "fanduel", "game_id": star["game_id"], "player_id": star["player_id"],
            "market": "player_points", "side": "over", "line": 20.5, "price": "+110",
            "stake": 20}  # fmt: skip
    under = over | {"book": "betmgm", "side": "under", "price": "2.05", "stake": 20.49}

    assert AnyClient(create_app(live), base_url="http://127.0.0.1").post(
        "/api/diary", json={"bets": [over]}
    ).status_code == 403  # fmt: skip
    for wrong in ({"stake": 0}, {"price": "x"}, {"line": None}, {"player_id": 1}, {"stake": 1e9}):
        assert web.post("/api/diary", json={"bets": [over, over | wrong]}).status_code == 422
    assert web.post("/api/diary", json={"bets": [over | {"book": "x"}]}).status_code == 404
    assert web.get("/api/diary").json()["bets"] == []  # all of them or none

    assert web.post("/api/diary", json={"bets": [over]}).json() == {"saved": 1}
    [bet] = web.get("/api/diary").json()["bets"]
    [cover] = bet["covers"]
    assert (cover["book"], cover["side"], cover["line"]) == ("betmgm", "under", 20.5)
    assert cover["stake"] == pytest.approx(42 / 2.05, abs=0.01)
    assert cover["profit"] == pytest.approx(42 - 20 - 42 / 2.05, abs=0.01)
    assert bet["profit"] is None and bet["covered"] == 0
    # A dollar on the other side covers next to nothing, so the rest is still offered.
    web.post("/api/diary", json={"bets": [under | {"stake": 1}]})
    small, large = web.get("/api/diary").json()["bets"]
    assert large["covered"] == pytest.approx(2.05 / 42) and small["covered"] == 1
    assert large["covers"][0]["stake"] == pytest.approx((42 - 2.05) / 2.05, abs=0.01)
    assert large["covers"][0]["profit"] == cover["profit"]
    assert web.post(f"/api/diary/{small['id']}/remove").json() == {"removed": True}
    # At a lower price of his own, both together would lose, whatever the feed says.
    web.post("/api/diary", json={"bets": [over | {"price": "1.9"}]})
    low = web.get("/api/diary").json()["bets"][0]
    assert low["covers"] == []
    web.post(f"/api/diary/{low['id']}/remove")
    web.post("/api/diary", json={"bets": [under]})
    shown = web.get("/api/diary").json()
    assert all(each["covered"] == 1 and each["covers"] == [] for each in shown["bets"])
    assert (shown["settled"], shown["profit"]) == (0, 0)

    ended = BOX.with_columns(
        game_id=pl.lit(star["game_id"]),
        player_id=pl.Series([star["player_id"], 12, 21]),
    )
    absent = ended.filter(pl.col("player_id") == 21)
    with database.opened(live.settings.database) as kept:
        assert settle_placed(kept, absent, TIP, early=True) == 0  # he may still be added
        assert settle_placed(kept, ended, TIP, early=True) == 2
        assert settle_placed(kept, ended, TIP) == 0
    shown = web.get("/api/diary").json()
    assert {each["result"] for each in shown["bets"]} == {"won", "lost"}
    assert shown["profit"] == pytest.approx(20 * 1.1 - 20.49)
    with database.opened(live.settings.database) as kept:
        settle_placed(kept, absent, TIP)  # the full box score corrects the first one
        assert [each["profit"] for each in diary(kept)] == [0, 0]

    number = shown["bets"][0]["id"]
    assert web.post(f"/api/diary/{number}/remove").json() == {"removed": True}
    assert web.post(f"/api/diary/{number}/remove").status_code == 404
    assert web.post(f"/api/diary/{10**20}/remove").status_code == 422
    # Ruled out since, but the bet was placed.
    gone = over | {"player_id": 1, "label": "Someone over 20.5 points"}
    assert web.post("/api/diary", json={"bets": [gone]}).status_code == 200


def test_new_picks_carry_the_time_they_were_found(connection, forecast, folder):
    offer_star(connection, forecast)
    board = read_board(connection, forecast, NOW)
    rated = {
        book: [replace(pick, rating=replace(pick.rating, broken=[])) for pick in picks]
        for book, picks in rate_board(forecast, board).items()
    }
    every = [pick for picks in rated.values() for pick in picks]
    log_picks(connection, DAY.isoformat(), board, every, NOW)
    log_picks(connection, DAY.isoformat(), board, every, NOW + timedelta(hours=1))
    since = found(connection, DAY.isoformat())
    assert set(since.values()) == {NOW}  # not the hour later at which it was seen again
    live = Live(Settings(data_dir=folder, _env_file=None))
    live.snapshot = Snapshot(NOW, forecast, board, rated, since)
    live.problem = None
    web = TestClient(create_app(live))
    latest = web.get("/api/status").json()["newest"]
    assert len(latest) == len(since)
    assert all(datetime.fromisoformat(each["found_at"]) == NOW for each in latest)
    [bet] = web.get("/api/board/fanduel").json()["bets"]
    assert datetime.fromisoformat(bet["found_at"]) == NOW


def test_one_sportsbook_cannot_push_out_the_new_picks_of_another(connection, forecast, folder):
    offer_star(connection, forecast)
    board = read_board(connection, forecast, NOW)
    [pick, *_] = rate_board(forecast, board)["fanduel"]
    passing = replace(pick.rating, broken=[])
    many = [
        replace(
            pick,
            label=f"player {number}",
            bet=replace(pick.bet, player_id=number),
            offer=replace(pick.offer, book="draftkings"),
            rating=replace(passing, score=number),
        )
        for number in range(60)
    ]
    rated = {"draftkings": many, "fanduel": [replace(pick, rating=passing)]}
    since = {place(each): NOW for picks in rated.values() for each in picks}
    latest = newest(Snapshot(NOW, forecast, board, rated, since))
    assert Counter(each["book"] for each in latest) == {"draftkings": 10, "fanduel": 1}
    assert "player 59" in [each["label"] for each in latest]  # the best of them come first


def test_every_sportsbook_can_be_chosen_at_once(client):
    web, star = client
    books = {book["key"]: {} for book in web.get("/api/status").json()["books"]}
    reply = web.post("/api/rate", json={"legs": [leg_of(star)], "books": books})
    assert reply.status_code == 200 and set(reply.json()["books"]) == set(books)


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"line": None}, "needs a line"),
        ({"line": -5.5}, "whole or half number"),
        ({"line": 20.3}, "whole or half number"),
        ({"side": "home"}, "not a side"),
        ({"market": "totals", "line": None, "player_id": None}, "needs a line"),
        ({"market": "totals", "line": 220.5}, "has no player"),
    ],
)
def test_bets_that_cannot_exist_get_a_clear_answer(client, change, words):
    web, star = client
    reply = web.post("/api/rate", json={"legs": [leg_of(star, **change)], "books": {"fanduel": {}}})
    assert reply.status_code == 422 and words in reply.json()["detail"]


def test_a_failure_on_a_screen_is_kept_in_the_log(client, caplog):
    web, _ = client
    report = {"text": "#games x is\nnot defined"}
    assert web.post("/api/problem", json=report).status_code == 403
    assert web.post("/api/problem", json=report, headers={"X-App": "1"}).status_code == 200
    assert "screen problem: #games x is not defined" in caplog.text


def test_parlays_use_only_the_bets_asked_for(connection, forecast, folder):
    # The surest bets of the day at a generous price, one from each game.
    good = Judgment(0.7, 0.0, 0.68, 20.0, [Factor("One", 0.05), Factor("Two", 0.05)], [])
    paid = Offer("fanduel", 1.6, 1, others=3, others_chance=0.66)
    picks = []
    for row in forecast.players.unique("game_id", maintain_order=True).iter_rows(named=True):
        bet = Bet(row["game_id"], Market.POINTS, Side.OVER, 9.5, row["player_id"])
        picks.append(Pick(bet, row["player_name"], good, paid, rate(bet.market, good, paid)))
    live = Live(Settings(data_dir=folder, _env_file=None))
    live.snapshot = Snapshot(
        NOW, forecast, read_board(connection, forecast, NOW), {"fanduel": picks}
    )
    web = TestClient(create_app(live))

    def parlays(chosen):
        bets = [asdict(pick.bet) for pick in chosen]
        reply = web.post("/api/parlays/fanduel", json={"bets": bets}).json()
        return [{leg["player_id"] for leg in parlay["legs"]} for parlay in reply]

    assert len(picks) == 3
    assert parlays(picks[1:]) == [{pick.bet.player_id for pick in picks[1:]}]
    assert len(parlays(picks)) == 3
    assert parlays(picks[:1]) == []


def leg_of(star, **changes):
    return {"game_id": star["game_id"], "market": "player_points", "side": "over", "line": 20.5,
            "player_id": star["player_id"], **changes}  # fmt: skip


def rate_at(web, legs, **books):
    reply = web.post("/api/rate", json={"legs": legs, "books": books})
    assert reply.status_code == 200
    return reply.json()


def test_service_judges_once_and_rates_at_each_book(client):
    web, star = client
    reply = rate_at(web, [leg_of(star)], fanduel={}, betmgm={"legs": ["+150"]}, bet365={})
    prices = {book: r["legs"][0] and r["legs"][0]["price"] for book, r in reply["books"].items()}
    assert prices == {"fanduel": 2.0, "betmgm": 2.5, "bet365": None}
    assert reply["books"]["fanduel"]["legs"][0]["own_chance"] == reply["judged"][0]["chance"]
    assert reply["books"]["betmgm"]["legs"][0]["own_chance"] == reply["judged"][0]["chance"]


def test_service_tells_what_the_others_think(client):
    web, star = client
    leg = leg_of(star)
    asked = {"game": leg["game_id"], "player": leg["player_id"], "price": 2.0}
    asked |= {key: leg[key] for key in ("market", "side", "line")}
    reply = web.get("/api/opinions/fanduel", params=asked)
    assert reply.status_code == 200
    assert set(reply.json()) == {"counted", "uncounted"}
    assert all(0 < each["chance"] < 1 and each["name"] for each in reply.json()["counted"])
    assert all(each["price"] > 1 and each["why"] for each in reply.json()["uncounted"])
    assert web.get("/api/opinions/fanduel", params=asked | {"player": 1}).status_code == 404
    assert web.get("/api/opinions/fanduel", params=asked | {"price": 0.5}).status_code == 422


def test_service_explains_what_it_cannot_rate(client):
    web, star = client
    junk = rate_at(web, [leg_of(star)], bet365={"legs": ["abc"]}, fanduel={})["books"]
    assert "abc" in junk["bet365"]["problem"]
    assert junk["fanduel"]["problem"] is None
    twice = {"legs": [leg_of(star), leg_of(star, line=22.5)], "books": {"fanduel": {}}}
    assert "same stat" in web.post("/api/rate", json=twice).json()["detail"]
    unknown = {"legs": [leg_of(star)], "books": {"nowhere": {}}}
    assert web.post("/api/rate", json=unknown).status_code == 404
    stranger = {"legs": [leg_of(star, player_id=1)], "books": {"fanduel": {}}}
    refused = web.post("/api/rate", json=stranger)
    assert refused.status_code == 422
    assert "bet 1: that player is out" in refused.json()["detail"]


def test_service_rates_a_parlay_at_the_typed_price(client):
    web, star = client
    game = next(g for g in web.get("/api/games").json() if g["game_id"] != star["game_id"])
    other = {"game_id": game["game_id"], "market": "h2h", "side": "home"}
    typed = {"legs": [None, "1.80"], "parlay": "3.50"}
    book = rate_at(web, [leg_of(star), other], fanduel=typed)["books"]["fanduel"]
    chance = book["legs"][0]["own_chance"] * book["legs"][1]["own_chance"]
    assert book["parlay"]["price"] == 3.5
    assert book["parlay"]["value"] == pytest.approx(3.5 * chance - 1)


def test_service_rates_a_same_game_parlay_from_its_whole_price(client):
    web, star = client
    threes = leg_of(star, market="player_threes", line=1.5)
    reply = rate_at(web, [leg_of(star), threes], bet365={"parlay": "2.60"}, fanduel={})
    apart = reply["judged"][0]["chance"] * reply["judged"][1]["chance"]
    assert reply["same_game"]
    assert reply["chance"] > apart
    mine = reply["books"]["bet365"]
    assert mine["parlay"]["value"] == pytest.approx(2.6 * reply["chance"] - 1)
    assert mine["legs"] == [None, None]  # no single prices were typed or listed
    assert reply["books"]["fanduel"]["parlay"] is None


def test_service_lists_lines_and_screens(client):
    web, star = client
    player = web.get(f"/api/player/{star['game_id']}/{star['player_id']}").json()
    assert player["offered"]["pts"] == {"lines": [20.5], "main": 20.5}
    assert player["chances"]["pts"][20] == pytest.approx(
        web.post("/api/rate", json={"legs": [leg_of(star)], "books": {"fanduel": {}}})
        .json()["judged"][0]["chance"], abs=1e-4,
    )  # fmt: skip
    assert web.get(f"/api/player/{star['game_id']}/1").status_code == 404
    assert "<title>NBA picks</title>" in web.get("/").text
    # Browsers refuse to run a script that is served as plain text.
    assert "javascript" in web.get("/app.js").headers["content-type"]


def test_service_says_when_it_is_not_ready(tmp_path):
    web = TestClient(create_app(Live(Settings(data_dir=tmp_path, _env_file=None))))
    assert web.get("/api/board/fanduel").status_code == 503
    assert web.get("/api/status").json()["problem"] == "getting ready"


def test_another_site_cannot_pose_as_this_app(client):
    web, _ = client
    assert web.get("/api/status").headers["content-security-policy"].startswith("default-src")
    assert AnyClient(web.app, base_url="http://evil.example").get("/api/status").status_code == 403


def test_any_failure_is_shown(monkeypatch):
    monkeypatch.setattr(Live, "_rate", lambda self, now: 1 / 0)
    live = Live(Settings(_env_file=None))
    live.refresh()
    assert "something went wrong" in live.problem


def test_only_the_apps_own_buttons_start_a_job(tmp_path):
    started = []
    jobs = Jobs(lambda: [], lambda: False, lambda name: not started.append(name))
    live = Live(Settings(data_dir=tmp_path, _env_file=None))
    web = TestClient(create_app(live, jobs=jobs))
    assert web.post("/api/run/train").status_code == 403  # as another website would ask
    assert web.post("/api/run/train", headers={"X-App": "1"}).status_code == 200
    assert started == ["train"]


def test_forecasts_are_compared_with_what_happened(connection, forecast):
    star = offer_star(connection, forecast)
    board = read_board(connection, forecast, NOW)
    rated = [pick for picks in rate_board(forecast, board).values() for pick in picks]
    day = forecast.day.isoformat()
    assert log_forecasts(connection, day, board, rated, NOW) == 1
    assert log_forecasts(connection, day, board, rated, NOW) == 1  # replaced, not repeated
    assert morning(connection).waiting == 1
    done = finished(star, forecast)
    assert grade_forecasts(connection, done, NOW) == 1
    assert grade_forecasts(connection, done, NOW) == 0
    result = morning(connection)
    assert (result.waiting, result.total.lines) == (0, 1)
    assert result.total.miss > 0 and list(result.days) == [day]


def test_only_a_phone_with_the_private_link_gets_in(tmp_path):
    live = Live(Settings(data_dir=tmp_path, _env_file=None))
    phone = Phone.load(tmp_path, 8321)
    assert Phone.load(tmp_path, 8321) == phone  # the same after a restart
    app = create_app(live, phone=phone)
    computer = TestClient(app, client=("127.0.0.1", 5000))
    assert computer.get("/api/status").status_code == 200

    stranger = TestClient(app, client=("192.168.1.9", 5000))
    for path in ("/", "/api/status", "/api/phone", "/docs", "/?key=wrong", "/?key=\u00e9"):
        reply = stranger.get(path)
        assert reply.status_code == 403
        assert phone.key not in reply.text

    mine = TestClient(app, client=("192.168.1.8", 5000))
    assert "<title>NBA picks</title>" in mine.get(f"/?key={phone.key}").text
    assert mine.get("/api/status").status_code == 200
    assert mine.get("/api/phone").status_code == 403


def test_the_code_to_scan_holds_the_private_link(monkeypatch):
    monkeypatch.setattr("nba_picks.service.phone._wifi_address", lambda: "192.168.1.7")
    invite = Phone("secret", 8321).invite()
    assert invite["link"] == "http://192.168.1.7:8321/?key=secret"
    assert invite["code"].startswith("data:image/svg+xml")
    monkeypatch.setattr("nba_picks.service.phone._wifi_address", lambda: None)
    assert Phone("secret", 8321).invite() is None


def test_markets_cover_everything_logged():
    assert {m.value for m in Market} >= {"h2h", "spreads", "totals"}
