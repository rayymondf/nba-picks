import httpx
import pytest

from nba_picks.odds import propline, the_odds_api
from nba_picks.odds.feed import FeedError, Poll
from nba_picks.odds.models import Market, Side
from nba_picks.odds.propline import PropLine
from nba_picks.odds.the_odds_api import TheOddsApi

SEEN = "2026-12-26T20:00:00Z"


def event(markets, book="fanduel", **book_fields):
    return {
        "id": 7, "home_team": "Boston Celtics", "away_team": "Chicago Bulls",
        "commence_time": "2026-12-27T00:00:00Z",
        "bookmakers": [{"key": book, "title": book, "markets": markets, **book_fields}],
    }  # fmt: skip


def prop(**fields):
    outcome = {"name": "Over", "description": "Jayson Tatum", "point": 27.5, "price": -115,
               "player_id": "nba:1628369", "last_seen_at": SEEN}  # fmt: skip
    return {"key": "player_points", "line_type": "main", "outcomes": [outcome], **fields}


def test_player_prop():
    (quote,) = propline.parse_odds([event([prop()])]).quotes
    assert (quote.market, quote.side, quote.line, quote.american) == (
        Market.POINTS, Side.OVER, 27.5, -115,
    )  # fmt: skip
    assert (quote.player, quote.region, quote.suspended) == ("Jayson Tatum", "ON", False)


def test_moneyline_sides():
    outcomes = [
        {"name": "Boston Celtics", "price": -200, "side": "home", "last_seen_at": SEEN},
        {"name": "Chicago Bulls", "price": 170, "last_seen_at": SEEN},
    ]
    quotes = propline.parse_odds([event([{"key": "h2h", "outcomes": outcomes}])]).quotes
    assert [q.side for q in quotes] == [Side.HOME, Side.AWAY]
    assert all(q.line is None for q in quotes)


@pytest.mark.parametrize(
    "fields",
    [
        {"period": "q1"},
        {"key": "player_first_basket"},
        {"key": "totals", "team": "Somebody else"},
        {"key": "h2h", "team": "Boston Celtics"},
        {"key": "home_total"},
    ],
    ids=["quarter", "unsupported market", "unknown team", "odd team bet", "our own name"],
)
def test_other_bets_are_ignored(fields):
    assert propline.parse_odds([event([prop(**fields)])]) == Poll()


@pytest.mark.parametrize(
    ("team", "market"),
    [("Boston Celtics", Market.HOME_TOTAL), ("Chicago Bulls", Market.AWAY_TOTAL)],
)
def test_team_totals(team, market):
    over = {"name": "Over", "price": -110, "point": 114.5, "last_seen_at": SEEN}
    row = {"key": "totals", "team": team, "line_type": "main", "outcomes": [over]}
    [quote] = propline.parse_odds([event([row])]).quotes
    assert (quote.market, quote.side, quote.line, quote.player) == (market, Side.OVER, 114.5, "")


@pytest.mark.parametrize(
    ("name", "side"),
    [("Yes", Side.OVER), ("Jayson Tatum", Side.OVER), ("No", Side.UNDER), ("Under", Side.UNDER)],
)
def test_double_doubles_are_a_yes_or_no_question(name, side):
    outcome = {"name": name, "description": "Jayson Tatum", "price": 150, "last_seen_at": SEEN}
    row = {"key": "player_double_double", "line_type": "main", "outcomes": [outcome]}
    [quote] = propline.parse_odds([event([row])]).quotes
    assert (quote.side, quote.line, quote.player) == (side, 0.5, "Jayson Tatum")


def test_extra_lines_are_read_and_marked():
    moved = propline.parse_odds([event([prop(line_type="alternate")])]).quotes
    assert [quote.extra for quote in moved] == [True]
    reach = {"name": "20+ Points", "description": "Jayson Tatum", "price": -300,
             "last_seen_at": SEEN}  # fmt: skip
    market = {"key": "player_points", "line_type": "milestone", "outcomes": [reach]}
    [quote] = propline.parse_odds([event([market])]).quotes
    assert (quote.side, quote.line, quote.extra) == (Side.OVER, 19.5, True)


def test_extra_lines_that_hard_rock_left_behind_are_not_read():
    def extra(line):
        outcome = prop()["outcomes"][0] | {"point": line}
        return prop(line_type="alternate", outcomes=[outcome])

    markets = [prop(), *map(extra, (24.5, 25.5, 26.5, 27.5, 28.5, 29.5, 31.5))]
    for book, kept in (("hardrock", [25.5, 26.5, 28.5, 29.5]), ("novig", None)):
        quotes = propline.parse_odds([event(markets, book)]).quotes
        lines = [quote.line for quote in quotes if quote.extra]
        assert lines == kept if kept else len(lines) == 7


def test_extra_game_lines_are_not_needed():
    total = {"name": "Over", "price": -110, "point": 230.5, "last_seen_at": SEEN}
    market = {"key": "totals", "line_type": "alternate", "outcomes": [total]}
    assert propline.parse_odds([event([market])]) == Poll()


def test_unknown_books_and_frozen_prices_are_ignored():
    assert propline.parse_odds([event([prop()], book="prizepicks")]) == Poll()
    assert propline.parse_odds([event([prop()], pregame_only=True)]) == Poll()


def test_withdrawn_market_is_marked():
    (quote,) = propline.parse_odds([event([prop(suspended_at=SEEN)])]).quotes
    assert quote.suspended


@pytest.mark.parametrize(("updated", "suspended"), [(SEEN, False), ("2026-12-26T20:09:00Z", True)])
def test_selection_the_book_stopped_sending_is_marked(updated, suspended):
    (quote,) = propline.parse_odds([event([prop(last_update=updated)])]).quotes
    assert quote.suspended is suspended


def test_one_bad_row_does_not_lose_the_rest():
    market = prop()
    market["outcomes"].append({**market["outcomes"][0], "price": 0})
    market["outcomes"].append({**market["outcomes"][0], "description": None})
    poll = propline.parse_odds([event([market])])
    assert len(poll.quotes) == 1
    assert poll.unreadable == {("7", "fanduel", "player_points")}


def test_request_sends_the_key_in_a_header_only():
    seen = []

    def reply(request):
        seen.append(request)
        return httpx.Response(200, json=[event([prop()])])

    feed = PropLine("secret", httpx.MockTransport(reply))
    assert len(feed.parse(feed.fetch()).quotes) == 1
    assert seen[0].headers["x-api-key"] == "secret"
    assert "secret" not in str(seen[0].url)
    assert "player_points" in seen[0].url.params["markets"]


def test_errors_never_show_the_key(monkeypatch):
    monkeypatch.setattr("nba_picks.odds.feed.time.sleep", lambda _: None)
    feed = TheOddsApi("secret", httpx.MockTransport(lambda _: httpx.Response(500)))
    with pytest.raises(FeedError) as error:
        feed.fetch()
    assert "secret" not in str(error.value)


def test_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr("nba_picks.odds.feed.time.sleep", lambda _: None)
    replies = iter([httpx.Response(503), httpx.Response(200, json=[])])
    assert PropLine("k", httpx.MockTransport(lambda _: next(replies))).fetch() == []


def test_used_up_daily_limit_is_not_retried():
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(429, headers={"retry-after": "40000"})

    with pytest.raises(FeedError):
        PropLine("k", httpx.MockTransport(reply)).fetch()
    assert len(calls) == 1


def test_ontario_lines():
    game = event([{"key": "spreads", "last_update": SEEN, "outcomes": [
        {"name": "Boston Celtics", "price": -110, "point": -5.5},
        {"name": "Chicago Bulls", "price": -110, "point": 5.5},
    ]}], book="betmgm_ca_on")  # fmt: skip
    feed = TheOddsApi(
        "k", httpx.MockTransport(lambda _: httpx.Response(200, json=[{**game, "id": "abc"}]))
    )
    home, away = feed.parse(feed.fetch()).quotes
    assert (home.book, home.region, home.side, home.line) == ("betmgm", "ON", Side.HOME, -5.5)
    assert (away.side, away.line) == (Side.AWAY, 5.5)


def test_one_bad_ontario_row_does_not_lose_the_rest():
    outcomes = [
        {"name": "Boston Celtics", "price": 0},
        {"name": "Chicago Bulls", "price": 170},
    ]
    markets = [{"key": "h2h", "last_update": SEEN, "outcomes": outcomes}]
    poll = the_odds_api.parse_odds([{**event(markets, book="betmgm_ca_on"), "id": "abc"}])
    assert [quote.side for quote in poll.quotes] == [Side.AWAY]
    assert poll.unreadable == {("abc", "betmgm", "h2h")}
