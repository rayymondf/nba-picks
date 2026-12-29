import csv
from datetime import UTC, date, datetime, timedelta

import polars as pl
import pytest

from nba_picks import collect, daily
from nba_picks.config import Settings
from nba_picks.odds.feed import FeedError, Poll
from nba_picks.odds.models import InjuryStatus, LineupSpot, Market, Quote, Side
from nba_picks.storage import archive, database
from nba_picks.tracking import price_check

START = datetime(2026, 12, 26, 20, tzinfo=UTC)


def at(minutes):
    return START + timedelta(minutes=minutes)


def quote(**changes):
    fields = {
        "source": "propline", "event_id": "7", "commence_time": at(300),
        "home_team": "Boston Celtics", "away_team": "Chicago Bulls", "book": "fanduel",
        "region": "ON", "market": Market.POINTS, "side": Side.OVER, "player": "Jayson Tatum",
        "line": 27.5, "american": -115, "seen_at": START,
    }  # fmt: skip
    return Quote(**{**fields, **changes})


def save(connection, quotes, minutes, unreadable=()):
    return database.save_poll(connection, Poll(quotes, set(unreadable)), at(minutes))


def history(connection, columns="american, suspended, is_current"):
    return connection.execute(f"SELECT {columns} FROM odds_quotes ORDER BY id").fetchall()


def test_same_price_extends_one_row(connection):
    assert save(connection, [quote()], 0) == 1
    assert save(connection, [quote(seen_at=at(10))], 10) == 0
    assert history(connection, "first_polled, last_polled, seen_at") == [
        tuple(database.stamp(at(n)) for n in (0, 10, 10))
    ]


def test_new_price_keeps_the_old_one(connection):
    save(connection, [quote()], 0)
    assert save(connection, [quote(american=-125)], 10) == 1
    assert history(connection) == [(-115, False, False), (-125, False, True)]


def test_moneyline_without_a_line_is_not_repeated(connection):
    moneyline = quote(market=Market.MONEYLINE, side=Side.HOME, player="", line=None)
    save(connection, [moneyline], 0)
    assert save(connection, [moneyline], 10) == 0


def test_pulled_props_are_marked_and_come_back(connection):
    other = quote(player="Derrick White", line=15.5)
    save(connection, [quote(), other], 0)
    save(connection, [other], 10)
    query = "SELECT suspended FROM odds_quotes WHERE is_current AND player = 'Jayson Tatum'"
    assert connection.execute(query).fetchall() == [(True,)]
    save(connection, [quote(), other], 20)
    assert connection.execute(query).fetchall() == [(False,)]


def test_book_outage_does_not_mark_bets_as_pulled(connection):
    save(connection, [quote(), quote(book="draftkings", region="unknown")], 0)
    save(connection, [quote()], 10)
    assert all(not suspended for _, suspended, _ in history(connection))


def test_two_feeds_for_one_book_stay_apart(connection):
    line = {"market": Market.TOTAL, "player": "", "line": 220.5, "book": "betmgm"}
    ontario = quote(source="the_odds_api", region="ON", american=-105, **line)
    save(connection, [quote(region="NJ", **line), ontario], 0)
    assert len(history(connection)) == 2


def injury(player="Jayson Tatum", status="questionable"):
    return InjuryStatus(
        player=player, player_id=None, team="Boston Celtics", status=status,
        official_status=None, detail="knee", status_since=None,
    )  # fmt: skip


def test_injury_changes_and_clearing(connection):
    database.save_injuries(connection, [injury(), injury("Derrick White", "out")], at(0))
    database.save_injuries(connection, [injury(status="out")], at(10))
    rows = connection.execute(
        "SELECT player, status FROM injury_history WHERE is_current ORDER BY player"
    ).fetchall()
    assert rows == [("Derrick White", "cleared"), ("Jayson Tatum", "out")]
    assert database.save_injuries(connection, [injury(status="out")], at(20)) == 0


def spot(player):
    return LineupSpot(
        event_id="7", game_date="2026-12-26", team="BOS", player=player, player_id=None,
        role="starter", status="expected",
    )  # fmt: skip


def test_scratched_starter_is_marked_dropped(connection):
    database.save_lineups(connection, [spot("Tatum"), spot("White")], at(0))
    database.save_lineups(connection, [spot("White")], at(10))
    rows = connection.execute(
        "SELECT player, role FROM lineup_history WHERE is_current ORDER BY player"
    ).fetchall()
    assert rows == [("Tatum", "dropped"), ("White", "starter")]


def test_unreadable_market_is_not_taken_for_a_pulled_bet(connection):
    save(connection, [quote(), quote(player="Derrick White")], 0)
    save(connection, [quote(player="Derrick White")], 10, {("7", "fanduel", "player_points")})
    assert all(not suspended for _, suspended, _ in history(connection))


class Feed:
    """Stands in for PropLine."""

    name = "propline"

    def __init__(self, result):
        self.result = result

    def fetch(self):
        return [{"raw": "reply"}]

    def parse(self, payload):
        if isinstance(self.result, Exception):
            raise self.result
        return Poll(self.result)

    def injuries(self):
        return [injury()]

    def lineups(self):
        return [spot("Tatum")]


def polls(connection):
    return connection.execute("SELECT job, rows, error FROM poll_log ORDER BY id").fetchall()


def test_all_jobs_on_one_connection(connection, tmp_path):
    feed = Feed([quote()])
    collect.collect_odds(connection, feed, tmp_path)
    collect.collect_injuries(connection, feed)
    collect.collect_lineups(connection, feed)
    assert polls(connection) == [
        ("odds:propline", 1, None), ("injuries", 1, None), ("lineups", 1, None),
    ]  # fmt: skip


def test_failed_poll_is_logged_and_keeps_the_reply(connection, tmp_path):
    assert collect.collect_odds(connection, Feed(KeyError("bookmakers")), tmp_path) == 0
    assert polls(connection) == [("odds:propline", 0, "KeyError: 'bookmakers'")]
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1


def test_feed_error_does_not_raise(connection, tmp_path):
    assert collect.collect_odds(connection, Feed(FeedError("HTTP 500")), tmp_path) == 0


def test_database_error_stops_only_its_own_job(connection, tmp_path):
    connection.execute("DROP TABLE injury_history")
    feed = Feed([quote()])
    collect.collect_odds(connection, feed, tmp_path)
    assert collect.collect_injuries(connection, feed) == 0
    collect.collect_lineups(connection, feed)
    log = polls(connection)
    assert [(job, rows) for job, rows, _ in log] == [
        ("odds:propline", 1), ("injuries", 0), ("lineups", 1),
    ]  # fmt: skip
    assert "injury_history" in log[1][2]


def fill(path, changes):
    with path.open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    for row in rows:
        row.update(app_line=row["line"], app_price=row["feed_price"])
        row.update(changes(row))
    with path.open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def sheet(connection, tmp_path, name="sheet.csv"):
    quotes = [quote(player=f"Player {n}") for n in range(20)]
    quotes += [quote(player="", market=Market.TOTAL, event_id=str(n)) for n in range(10)]
    save(connection, quotes, 0)
    path = tmp_path / name
    assert price_check.write_sheet(connection, path, at(5), seed=1) == 20
    return path


@pytest.mark.parametrize(
    ("changes", "verdict"),
    [
        (lambda row: {}, "PASS"),
        (lambda row: {"app_price": "1.87"}, "PASS"),  # -115 shown as decimal odds
        (lambda row: {"app_price": "-130"}, "FAIL"),
        (lambda row: {"app_line": "99.5"}, "FAIL"),
        (lambda row: {"app_price": ""}, "NEED MORE"),
    ],
    ids=["identical", "decimal", "worse price", "different line", "left blank"],
)
def test_price_check(connection, tmp_path, changes, verdict):
    path = sheet(connection, tmp_path)
    fill(path, changes)
    (result,) = price_check.score_sheets([path])
    assert (result.compared + result.blank, result.verdict) == (20, verdict)


def test_a_filled_sheet_is_never_overwritten(connection, tmp_path):
    sheet(connection, tmp_path)
    with pytest.raises(FileExistsError):
        sheet(connection, tmp_path)


def test_a_typing_mistake_names_the_row(connection, tmp_path):
    path = sheet(connection, tmp_path)
    fill(path, lambda row: {"app_line": "O 27.5"})
    with pytest.raises(ValueError, match="sheet.csv row 2"):
        price_check.score_sheets([path])


@pytest.mark.parametrize("seen, polled", [(0, 0), (0, 58)], ids=["not polled", "feed is stale"])
def test_old_prices_are_not_put_on_the_sheet(connection, tmp_path, seen, polled):
    save(connection, [quote(seen_at=at(seen))], polled)
    assert price_check.write_sheet(connection, tmp_path / "s.csv", at(60)) == 0


def test_news_for_the_model(connection):
    database.save_injuries(
        connection,
        [injury(status="out"), injury("Al Horford", "probable"), injury("Hurt", "questionable")],
        at(0),
    )
    sitting = spot("Suited").model_copy(update={"role": "inactive"})
    database.save_lineups(connection, [spot("Tatum"), sitting], at(0))
    day = date(2026, 12, 26)
    assert database.load_news(connection, day, at(5)).fresh is False
    database.log_poll(connection, "injuries", at(0), 2, None)
    news = database.load_news(connection, day, at(5))
    assert (news.fresh, len(news.out), news.starters) == (True, 2, {"Tatum"})
    assert "Suited" in news.out
    assert news.uncertain == {"Hurt"}
    # Cleared before tip-off, but it still counts that he was doubted.
    database.save_injuries(connection, [injury(status="out")], at(10))
    news = database.load_news(connection, day, at(11))
    assert (news.uncertain, news.doubted) == (set(), {"Hurt"})
    later = database.load_news(connection, date(2026, 12, 29), at(11))
    assert later.doubted == set()


def test_the_model_gets_the_short_team_names_of_the_box_scores(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    moved = {"New Man": "GSW", "Other Man": "UTA", "Old Man": "BOS"}
    spots = [spot(name).model_copy(update={"team": team}) for name, team in moved.items()]
    with database.opened(settings.database) as connection:
        database.save_lineups(connection, spots, datetime.now(UTC))
    found = daily.read_news(settings, date(2026, 12, 26)).teams
    assert found == {"new man": "gs", "other man": "utah", "old man": "bos"}


@pytest.mark.parametrize(("since", "is_out"), [(8, True), (2, False)])
def test_a_new_absence_beats_the_report_of_the_last_game(connection, since, is_out):
    """At 8 hours, 11 PM the evening before, he was ruled out of the next game."""
    news = {"status": "out", "official_status": "Available", "status_since": at(60 * since)}
    database.save_injuries(connection, [injury().model_copy(update=news)], at(60 * since))
    found = database.load_news(connection, date(2026, 12, 27), at(60 * 9))
    assert found.out == ({"Jayson Tatum"} if is_out else set())


def test_prices_during_a_game_are_not_saved(connection):
    extra = {"extra": True, "line": 30.5}
    database.save_poll(connection, Poll(quotes=[quote(**extra), quote()]), at(0))
    after = quote().commence_time + timedelta(minutes=5)
    live = Poll(quotes=[quote(**extra, american=900), quote(american=900)])
    database.save_poll(connection, live, after)
    assert connection.execute("SELECT american FROM extra_lines").fetchall() == [
        (quote().american,)
    ]
    assert connection.execute("SELECT count(*) FROM odds_quotes").fetchone() == (1,)


def test_extra_lines_keep_only_their_last_price(connection):
    extra = {"extra": True, "line": 30.5}
    first = Poll(quotes=[quote(**extra), quote()])
    database.save_poll(connection, first, at(0))
    later = Poll(quotes=[quote(**extra, american=150), quote()])
    database.save_poll(connection, later, at(3))
    rows = connection.execute("SELECT line, american FROM extra_lines").fetchall()
    assert rows == [(30.5, 150)]
    assert connection.execute("SELECT count(*) FROM odds_quotes").fetchone() == (1,)
    database.save_poll(connection, Poll(), at(60 * 24 * 9))
    assert connection.execute("SELECT count(*) FROM extra_lines").fetchone() == (0,)


def test_extra_lines_know_how_long_their_price_has_stood(connection, tmp_path):
    def since(american, minute):
        extra = quote(extra=True, line=30.5, american=american)
        database.save_poll(connection, Poll(quotes=[extra]), at(minute))
        return connection.execute("SELECT since FROM extra_lines").fetchone()[0]

    first = since(150, 0)
    assert since(150, 10) == first
    moved = since(160, 20)
    assert moved > first
    # A database from before this column gets it, and fills it at the next look.
    connection.execute("ALTER TABLE extra_lines DROP COLUMN since")
    database.connect(tmp_path / "test.db").close()
    assert since(160, 30) > moved


def test_only_the_opening_and_closing_price_of_a_past_game_stay(connection):
    for minute, american in ((0, -115), (10, -120), (20, -125), (310, 400)):
        save(connection, [quote(american=american)], minute)
    assert database.thin_out(connection, at(300) + timedelta(days=2)) == 0
    assert database.thin_out(connection, at(300) + timedelta(days=4)) == 1
    kept = connection.execute("SELECT american FROM odds_quotes ORDER BY id").fetchall()
    assert kept == [(-115,), (-125,)]


def test_every_price_change_of_a_past_day_is_kept_in_a_file(connection, tmp_path):
    for minute, american in ((0, -115), (10, -120), (20, -125), (310, 400)):
        save(connection, [quote(american=american)], minute)
    save(connection, [quote(american=-125), quote(line=30.5, american=150, extra=True)], 30)
    day = at(300).date()
    during = at(300) + timedelta(hours=1)
    assert archive.save_past_days(connection, tmp_path, during) == []
    after = at(300) + timedelta(days=1)
    assert archive.save_past_days(connection, tmp_path, after) == [day - timedelta(days=1)]
    assert archive.save_past_days(connection, tmp_path, after) == []
    kept = pl.read_parquet(tmp_path / f"{day - timedelta(days=1)}.parquet")
    assert kept["american"].to_list() == [-115, -120, -125, 150]
    assert kept["extra"].to_list() == [False, False, False, True]
    assert kept["first_polled"][1] == at(10)


def test_closing_prices_from_during_the_game_are_forgotten_once(tmp_path):
    path = tmp_path / "old.db"
    old = database.connect(path)
    save(old, [quote(american=-110)], 0)
    fields = ("version", "made_at", "day", "commence_time", "recommended", "book", "label",
              "game_id", "market", "side", "line", "player_id", "price", "chance", "push",
              "cautious", "expected", "score", "grade", "value", "factors", "source", "region",
              "event_id", "feed_player", "closing_line", "closing_price")  # fmt: skip
    for player_id, closing_price in ((1, 21 / 11), (2, 10.0)):
        values = ("v", "m", "d", database.stamp(at(300)), 1, "fanduel", "l", 1, "player_points",
                  "over", 27.5, player_id, 1.9, 0.6, 0, 0.6, 28, 70, "A", 0.1, "{}", "propline",
                  "ON", "7", "Jayson Tatum", 27.5, closing_price)  # fmt: skip
        old.execute(
            f"INSERT INTO picks ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
            values,
        )
    old.execute("PRAGMA user_version = 0")
    old.close()
    with database.opened(path) as connection:
        kept = connection.execute("SELECT player_id, closing_price FROM picks").fetchall()
    assert kept == [(1, pytest.approx(21 / 11)), (2, None)]
