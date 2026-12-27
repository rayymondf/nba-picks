import csv
from datetime import UTC, datetime, timedelta

import pytest

from nba_picks.odds import collect, price_check
from nba_picks.odds.feed import FeedError
from nba_picks.odds.models import InjuryStatus, LineupSpot, Market, Quote, Side
from nba_picks.storage import database

pytestmark = pytest.mark.postgres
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


def history(connection, columns="american, suspended, is_current"):
    return connection.execute(f"SELECT {columns} FROM odds_quotes ORDER BY id").fetchall()


def test_same_price_extends_one_row(connection):
    assert database.save_quotes(connection, [quote()], at(0)) == 1
    assert database.save_quotes(connection, [quote(seen_at=at(10))], at(10)) == 0
    assert history(connection, "first_polled, last_polled, seen_at") == [(at(0), at(10), at(10))]


def test_new_price_keeps_the_old_one(connection):
    database.save_quotes(connection, [quote()], at(0))
    assert database.save_quotes(connection, [quote(american=-125)], at(10)) == 1
    assert history(connection) == [(-115, False, False), (-125, False, True)]


def test_moneyline_without_a_line_is_not_repeated(connection):
    moneyline = quote(market=Market.MONEYLINE, side=Side.HOME, player="", line=None)
    database.save_quotes(connection, [moneyline], at(0))
    assert database.save_quotes(connection, [moneyline], at(10)) == 0


def test_pulled_props_are_marked_and_come_back(connection):
    other = quote(player="Derrick White", line=15.5)
    database.save_quotes(connection, [quote(), other], at(0))
    database.save_quotes(connection, [other], at(10))
    query = "SELECT suspended FROM odds_quotes WHERE is_current AND player = 'Jayson Tatum'"
    assert connection.execute(query).fetchall() == [(True,)]
    database.save_quotes(connection, [quote(), other], at(20))
    assert connection.execute(query).fetchall() == [(False,)]


def test_book_outage_does_not_mark_bets_as_pulled(connection):
    database.save_quotes(connection, [quote(), quote(book="draftkings", region="unknown")], at(0))
    database.save_quotes(connection, [quote()], at(10))
    assert all(not suspended for _, suspended, _ in history(connection))


def test_two_feeds_for_one_book_stay_apart(connection):
    line = {"market": Market.TOTAL, "player": "", "line": 220.5, "book": "betmgm"}
    ontario = quote(source="the_odds_api", region="ON", american=-105, **line)
    database.save_quotes(connection, [quote(region="NJ", **line), ontario], at(0))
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


def test_scratched_starter_is_marked_dropped(connection):
    def spot(player):
        return LineupSpot(
            event_id="7", game_date="2026-12-26", team="BOS", player=player, player_id=None,
            role="starter", status="expected",
        )  # fmt: skip

    database.save_lineups(connection, [spot("Tatum"), spot("White")], at(0))
    database.save_lineups(connection, [spot("White")], at(10))
    rows = connection.execute(
        "SELECT player, role FROM lineup_history WHERE is_current ORDER BY player"
    ).fetchall()
    assert rows == [("Tatum", "dropped"), ("White", "starter")]


class Feed:
    name = "propline"

    def __init__(self, result, payload):
        self.result, self.last_payload = result, payload

    def quotes(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_failed_poll_is_logged_and_keeps_the_reply(connection, tmp_path):
    feed = Feed(KeyError("bookmakers"), [{"odd": "format"}])
    assert collect.collect_odds(connection, feed, tmp_path) == 0
    assert connection.execute("SELECT job, rows, error FROM poll_log").fetchall() == [
        ("odds:propline", 0, "KeyError: 'bookmakers'")
    ]
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1


def test_feed_error_does_not_raise(connection, tmp_path):
    assert collect.collect_odds(connection, Feed(FeedError("HTTP 500"), None), tmp_path) == 0
    assert list(tmp_path.rglob("*.json.gz")) == []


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


@pytest.mark.parametrize(
    ("changes", "passed"),
    [
        (lambda row: {}, True),
        (lambda row: {"app_price": "1.87"}, True),  # -115 shown as decimal odds
        (lambda row: {"app_price": "-130"}, False),
        (lambda row: {"app_line": "99.5"}, False),
    ],
    ids=["identical", "decimal", "worse price", "different line"],
)
def test_price_check(connection, tmp_path, changes, passed):
    quotes = [quote(player=f"Player {n}") for n in range(20)]
    quotes += [quote(player="", market=Market.TOTAL, event_id=str(n)) for n in range(10)]
    database.save_quotes(connection, quotes, at(0))
    path = tmp_path / "sheet.csv"
    assert price_check.write_sheet(connection, path, at(5), seed=1) == 15
    fill(path, changes)
    (result,) = price_check.score_sheet(path)
    assert (result.compared, result.passed) == (15, passed)


def test_old_prices_are_not_put_on_the_sheet(connection, tmp_path):
    database.save_quotes(connection, [quote()], at(0))
    assert price_check.write_sheet(connection, tmp_path / "s.csv", at(60)) == 0
