import ast
import inspect
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import product

import numpy as np
import polars as pl
import pytest
from test_database import quote
from test_model import DAYS, START, league, save

from nba_picks.model import tonight
from nba_picks.odds.models import YES_OR_NO, Market, Side
from nba_picks.rating import judge as judging
from nba_picks.rating import score as scoring
from nba_picks.rating.board import OPPOSITE, Board, read_board
from nba_picks.rating.judge import STAT_OF, Bet, Factor, Judgment, judge
from nba_picks.rating.picks import rate_board, rate_own, top_parlays, top_picks
from nba_picks.rating.score import (
    MAX_GAME_GAP,
    MIN_REALISTIC,
    MIN_VALUE,
    Leg,
    Offer,
    rate,
    rate_parlay,
)
from nba_picks.rating.together import chance_together, link
from nba_picks.stats.names import nickname
from nba_picks.storage import database

DAY = START + timedelta(days=2 * DAYS)
BASIC = [Market.POINTS, Market.REBOUNDS, Market.ASSISTS, Market.THREES]
GOOD = [Factor("Pace", 0.02), Factor("Teammates out", 0.03)]


def judged(chance=0.62, cautious=0.60, push=0.0, factors=GOOD, problems=()):
    return Judgment(chance, push, cautious, 25.0, list(factors), list(problems))


def offer(price=1.8, **changes):
    values = {"book": "fanduel", "price": price, "age_minutes": 1, "books": 3,
              "best_price": price, "market_chance": 0.55}  # fmt: skip
    return Offer(**{**values, **changes})


@pytest.fixture(scope="module")
def forecast(tmp_path_factory):
    folder = tmp_path_factory.mktemp("rating")
    save(folder, league(), DAY)
    return tonight.forecast(folder, [2026], DAY, tonight.News(known=True))


def test_judging_never_sees_a_price():
    names = {node.id for node in ast.walk(ast.parse(inspect.getsource(judging)))
             if isinstance(node, ast.Name)}  # fmt: skip
    assert not names & {"Offer", "price", "american", "odds", "read_board"}
    assert set(inspect.signature(judge).parameters) == {"forecast", "bet"}


def test_market_opinion_holds_a_bet_back_but_never_changes_its_numbers():
    near = rate(Market.POINTS, judged(), offer(market_chance=0.55))
    far = rate(Market.POINTS, judged(), offer(market_chance=0.40))
    assert near.recommended and not far.recommended
    assert (near.score, near.value, near.parts) == (far.score, far.value, far.parts)


def test_only_part_of_an_edge_is_trusted():
    rating = rate(Market.POINTS, judged(), offer())
    assert rating.realistic is not None and 0 < rating.realistic < rating.value
    small = rate(Market.POINTS, judged(0.58, 0.57), offer(market_chance=0.53))
    assert not small.recommended and any("that small" in rule for rule in small.broken)
    unchecked = rate(Market.POINTS, judged(), offer(market_chance=None))
    assert unchecked.realistic is None and not unchecked.recommended and unchecked.stake == 0


def test_judging_many_bets_at_once_changes_nothing(forecast):
    bets = [
        Bet(row["game_id"], market, side, line, row["player_id"])
        for row in forecast.players.head(4).iter_rows(named=True)
        for market in STAT_OF
        for side in (Side.OVER, Side.UNDER)
        for line in (6.5, 9.0)
    ]
    alone = [judge(replace(forecast, known={}, judged={}), bet) for bet in bets[:12]]
    judging.prepare(forecast, bets)
    assert [judge(forecast, bet) for bet in bets[:12]] == alone


@pytest.mark.parametrize(
    ("judgment", "price", "words"),
    [
        (judged(), offer(1.63), "expected return"),
        (judged(cautious=0.54), offer(), "a little too high"),
        (judged(chance=0.35, cautious=0.34), offer(3.2, market_chance=0.3), "it wins only 35%"),
        (judged(), offer(age_minutes=6), "minutes old"),
        (judged(), offer(books=1), "second sportsbook"),
        (judged(factors=[Factor("Pace", 0.05)]), offer(), "fewer than two"),
        (judged(factors=[*GOOD, Factor("Rest", -0.03)]), offer(), "strongly against"),
        (judged(problems=["listed as questionable"]), offer(), "questionable"),
    ],
)
def test_each_broken_rule_blocks_the_pick(judgment, price, words):
    rating = rate(Market.POINTS, judgment, price)
    assert any(words in problem for problem in rating.broken)
    assert not rating.recommended
    assert rating.stake == 0


@pytest.mark.parametrize(
    ("judgment", "price", "rule"),
    [
        (judged(), offer(), None),  # a pick, so no rule holds it back
        (judged(factors=[Factor("Pace", 0.05)]), offer(), "Two reasons for it"),
        (judged(factors=[*GOOD, Factor("Rest", -0.03)]), offer(), "Nothing strongly against it"),
        (judged(factors=[*GOOD, Factor("Rest", -0.03), Factor("Pace", -0.04)]), offer(),
         "Nothing strongly against it"),
        (judged(factors=[Factor("Rest", -0.03)]), offer(), None),  # two rules
        (judged(), offer(books=1), "A second sportsbook"),
        (judged(), offer(game_gap=0.21), "Same view of the game"),
        (judged(cautious=0.54), offer(), "Careful return"),
        (judged(0.58, 0.57), offer(market_chance=0.53), "Realistic return"),
        (judged(), offer(age_minutes=6), None),  # says nothing about the bet itself
    ],
)  # fmt: skip
def test_a_bet_held_back_by_one_rule_names_it(judgment, price, rule):
    assert rate(Market.POINTS, judgment, price).held_back_by == rule


def test_every_rule_on_trial_is_a_real_message():
    code = "".join(inspect.getsource(module) for module in (judging, scoring))
    for words in scoring.RULES_ON_TRIAL.keys() - {scoring.TOO_SMALL}:
        assert code.count(words) >= 2  # in the list, and where the problem is written


def test_a_good_bet_is_recommended_with_a_small_stake():
    rating = rate(Market.POINTS, judged(), offer())
    assert rating.recommended
    assert rating.value == pytest.approx(0.116)
    assert rating.stake == 0.01  # quarter Kelly would be more, so the cap applies


@pytest.mark.parametrize("push", [0.0, 0.08])
def test_the_lowest_price_worth_taking(push):
    opinion = judged(0.55, 0.53, push=push)
    worth = rate(Market.POINTS, opinion, offer(1.5)).worth_from
    enough = rate(Market.POINTS, opinion, offer(worth + 0.001))
    too_low = rate(Market.POINTS, opinion, offer(worth - 0.001))
    assert (
        min(enough.value - MIN_VALUE, enough.cautious_value, enough.realistic - MIN_REALISTIC) >= 0
    )
    assert (
        min(too_low.value - MIN_VALUE, too_low.cautious_value, too_low.realistic - MIN_REALISTIC)
        < 0
    )
    assert enough.worth_from == pytest.approx(worth)


def test_spreads_are_not_recommended_while_unproven():
    assert not rate(Market.SPREAD, judged(), offer()).recommended


def test_scores_reward_return_and_low_risk():
    base = rate(Market.POINTS, judged(), offer()).score
    assert rate(Market.POINTS, judged(), offer(1.9)).score > base
    safer = rate(Market.POINTS, judged(0.70, 0.68), offer(1.116 / 0.62 * 0.62 / 0.70))
    assert safer.parts["Risk"] > rate(Market.POINTS, judged(), offer()).parts["Risk"]
    perfect = rate(Market.POINTS, judged(0.75, 0.75), offer(2.0))
    assert perfect.score == 100


def test_a_tie_returns_the_stake():
    rating = rate(Market.POINTS, judged(0.5, 0.5, push=0.1), offer(2.0))
    assert rating.value == pytest.approx(0.1)


def leg(
    game, judgment=None, player=None, market=Market.POINTS, side=Side.OVER, home=True, **changes
):
    return Leg(
        Bet(game, market, side, 20.5, player or game),
        judgment or judged(0.70, 0.68),
        offer(1.6, market_chance=0.65, **changes),
        home,
    )


def test_parlay_multiplies_legs_from_different_games():
    rating = rate_parlay([leg(1), leg(2)])
    assert rating.value == pytest.approx(0.49 * 2.56 - 1)
    assert rating.recommended
    typed = rate_parlay([leg(1), leg(2)], price=2.0)
    assert typed.value == pytest.approx(0.49 * 2.0 - 1)


def test_parlay_leg_that_ties_drops_out():
    tied = judged(0.5, 0.5, push=0.1)
    rating = rate_parlay([leg(1, tied), leg(2)])
    assert rating.value == pytest.approx((0.5 * 1.6 + 0.1) * (0.7 * 1.6) - 1)


def test_same_game_parlay_uses_the_link_and_the_whole_price():
    points, threes = leg(1), leg(1, market=Market.THREES)
    with pytest.raises(ValueError, match="type the price"):
        rate_parlay([points, threes])
    rating = rate_parlay([points, threes], price=2.0)
    assert rating.value > 0.49 * 2.0 - 1 + 0.1
    assert rating.value < 0.70 * 2.0 - 1  # never likelier than its least likely leg
    assert rating.parts["Payout against other books"] == 0
    with pytest.raises(ValueError, match="cannot tie"):
        rate_parlay([leg(1, judged(push=0.1)), threes], price=2.0)
    with pytest.raises(ValueError, match="same sportsbook"):
        rate_parlay([leg(1), leg(2, book="betmgm")])


POINTS = Bet(1, Market.POINTS, Side.OVER, 20.5, 11)
HOMES = {11: True, 12: True, 21: False}


def together(*bets, chance=0.5):
    return chance_together(bets, [chance] * len(bets), HOMES)


def test_two_even_bets_match_the_known_formula():
    rebounds = Bet(1, Market.REBOUNDS, Side.OVER, 7.5, 11)
    assert together(POINTS, rebounds) == pytest.approx(0.25 + np.arcsin(0.28) / (2 * np.pi))


def test_links_point_the_right_way():
    def bet(market, side, player=None, line=5.5):
        return Bet(1, market, side, line, player)

    threes = bet(Market.THREES, Side.OVER, 11)
    assert together(POINTS, threes) > 0.35
    assert together(POINTS, bet(Market.THREES, Side.UNDER, 11)) < 0.15
    assert together(POINTS, bet(Market.POINTS, Side.OVER, 12)) < 0.25
    assert together(POINTS, bet(Market.POINTS, Side.OVER, 21)) == 0.25
    assert together(POINTS, bet(Market.MONEYLINE, Side.HOME)) > 0.25
    assert together(POINTS, bet(Market.MONEYLINE, Side.AWAY)) < 0.25
    visitor = bet(Market.POINTS, Side.OVER, 21)
    assert together(visitor, bet(Market.SPREAD, Side.AWAY)) > 0.25
    assert together(POINTS, bet(Market.TOTAL, Side.UNDER)) < 0.25
    assert together(POINTS, replace(threes, game_id=2)) == 0.25


def test_outcomes_of_linked_bets_add_up_to_one():
    chances = {Side.OVER: 0.62, Side.UNDER: 0.38}
    total = 0.0
    for sides in product(chances, repeat=3):
        bets = [
            Bet(1, market, side, 5.5, 11)
            for market, side in zip(
                (Market.POINTS, Market.REBOUNDS, Market.THREES), sides, strict=True
            )
        ]
        total += chance_together(bets, [chances[side] for side in sides], HOMES)
    assert total == pytest.approx(1, abs=1e-4)


def test_every_mix_of_six_legs_has_a_chance():
    everything = [Bet(1, market, Side.OVER, 5.5, 11) for market in BASIC]
    everything += [Bet(1, Market.MONEYLINE, Side.HOME), Bet(1, Market.TOTAL, Side.OVER, 220.5)]
    for sides in product((1, -1), repeat=6):
        flipped = [
            bet if keep == 1 else replace(bet, side=OPPOSITE[bet.side])
            for bet, keep in zip(everything, sides, strict=True)
        ]
        assert 0 <= together(*flipped) <= 0.5


def test_combined_stats_are_linked_with_their_parts():
    both = replace(POINTS, market=Market.POINTS_REBOUNDS)
    rebounds = replace(POINTS, market=Market.REBOUNDS)
    homes = {POINTS.player_id: True}
    assert 0.9 < link(POINTS, both, homes) < 1
    assert link(rebounds, both, homes) > link(rebounds, POINTS, homes)
    counts = [market for market in STAT_OF if market not in YES_OR_NO]
    for first, second in product(counts, repeat=2):
        if first != second:
            pair = replace(POINTS, market=first), replace(POINTS, market=second)
            assert 0 < link(*pair, homes) < 1
    assert 0 <= together(POINTS, rebounds, both) <= 0.5


def test_two_bets_on_one_result_are_refused():
    with pytest.raises(ValueError, match="same stat"):
        together(POINTS, replace(POINTS, line=25.5))
    with pytest.raises(ValueError, match="same result"):
        together(Bet(1, Market.MONEYLINE, Side.HOME), Bet(1, Market.SPREAD, Side.HOME, -4.5))


def test_both_sides_of_a_bet_add_up(forecast):
    game = forecast.games.item(0, "game_id")
    player = forecast.players.filter(forecast.players["game_id"] == game).item(0, "player_id")
    for market, sides, line, who in (
        (Market.POINTS, (Side.OVER, Side.UNDER), 14.0, player),
        (Market.TOTAL, (Side.OVER, Side.UNDER), 210.0, None),
        (Market.MONEYLINE, (Side.HOME, Side.AWAY), None, None),
    ):
        first, second = (judge(forecast, Bet(game, market, side, line, who)) for side in sides)
        assert first.chance + second.chance + first.push == pytest.approx(1)
        assert 0 <= first.cautious <= first.chance
        assert first.factors and first.factors[0].effect == pytest.approx(
            -second.factors[0].effect, abs=0.02
        )
    home = judge(forecast, Bet(game, Market.SPREAD, Side.HOME, -5.5))
    away = judge(forecast, Bet(game, Market.SPREAD, Side.AWAY, 5.5))
    easier = judge(forecast, Bet(game, Market.SPREAD, Side.HOME, 5.5))
    assert home.chance + away.chance == pytest.approx(1)
    assert easier.chance > home.chance


def test_nicknames_join_the_two_spellings():
    assert nickname("LA Clippers") == nickname("Los Angeles Clippers")
    assert nickname("Los Angeles Lakers") != nickname("Los Angeles Clippers")


NOW = datetime(DAY.year, DAY.month, DAY.day, 20, tzinfo=UTC)


def board_with(connection, forecast, prices):
    game = forecast.schedule.row(0, named=True)
    player = forecast.players.filter(forecast.players["game_id"] == game["game_id"]).row(
        0, named=True
    )
    rows = [
        quote(
            event_id="1", home_team=game["home_name"], away_team=game["away_name"], book=book,
            market=Market.POINTS, side=side, player=name or player["player_name"], line=line,
            american=american, seen_at=NOW, commence_time=NOW + timedelta(hours=3),
        )
        for book, side, line, american, name in prices
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), NOW)
    return player, read_board(connection, forecast, NOW + timedelta(minutes=2))


@pytest.mark.parametrize("apart", [False, True])
def test_a_game_the_books_see_very_differently_holds_its_players_back(connection, forecast, apart):
    game = forecast.schedule.row(0, named=True)
    # A bet at even money when we also call it even, or one that nearly always wins.
    home = (
        -3000
        if apart
        else 100 * (1 - 2 * (forecast.home_wins_by_more_than(game["game_id"], 0) > 0.5))
    )
    rows = [
        quote(
            event_id="1", home_team=game["home_name"], away_team=game["away_name"], book="fanduel",
            market=Market.MONEYLINE, side=side, player="", line=None, american=american,
            seen_at=NOW, commence_time=NOW + timedelta(hours=3),
        )
        for side, american in ((Side.HOME, home), (Side.AWAY, -home))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), NOW)
    player, board = board_with(
        connection, forecast,
        [("betmgm", Side.OVER, 20.5, -110, None), ("betmgm", Side.UNDER, 20.5, -110, None)],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 20.5, player["player_id"])
    gap = board.offers[bet]["betmgm"].game_gap
    assert (gap > MAX_GAME_GAP) == apart
    problems = rate(Market.POINTS, judged(), offer(game_gap=gap)).broken
    assert any("wait for the lineups" in problem for problem in problems) == apart


def test_a_price_that_must_be_a_mistake_is_held_back(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 0.5, 7500, None), ("draftkings", Side.OVER, 0.5, -400, None),
         ("draftkings", Side.UNDER, 0.5, 280, None), ("betrivers", Side.OVER, 0.5, -420, None)],
    )  # fmt: skip
    bet = next(bet for bet in board.offers if bet.side is Side.OVER)
    offers = board.offers[bet]
    assert offers["draftkings"].best_price == offers["draftkings"].price  # not 76.0
    mistake = "it pays far more than at every other sportsbook, so it looks like a mistake"
    ours = judged(chance=0.80, cautious=0.78)
    assert rate(Market.POINTS, ours, offers["fanduel"]).broken == [mistake]
    typed = Offer("bet365", 1.80, None, 3, 1.80, 0.77)
    assert mistake not in rate(Market.POINTS, ours, typed).broken  # it could be a boosted price


def test_board_groups_books_and_removes_their_margin(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 9.5, -110, None), ("fanduel", Side.UNDER, 9.5, -110, None),
         ("betmgm", Side.OVER, 9.5, 100, None), ("fanduel", Side.OVER, 3.5, -110, "Nobody Known")],
    )  # fmt: skip
    offers = board.offers[
        Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    ]
    assert offers["fanduel"].books == 2
    assert offers["fanduel"].best_price == 2.0
    assert offers["fanduel"].market_chance == pytest.approx(0.5)
    assert offers["fanduel"].age_minutes == pytest.approx(2)
    assert board.unmatched == {"Nobody Known"}
    rated = rate_board(forecast, board)
    assert set(rated) == {"fanduel", "betmgm"}
    best = top_picks(rated["fanduel"])
    assert len({pick.bet.player_id for pick in best}) == len(best)
    assert top_parlays(best) == []


def test_own_bet_uses_the_typed_price_or_the_feed(connection, forecast):
    player, board = board_with(connection, forecast, [("fanduel", Side.OVER, 9.5, -110, None)])
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    assert rate_own(forecast, board, bet, "fanduel").offer.price == pytest.approx(1.909, abs=0.001)
    typed = rate_own(forecast, board, bet, "bet365", price=2.1)
    assert (typed.offer.price, typed.offer.best_price, typed.offer.books) == (2.1, 2.1, 2)
    assert typed.judgment == rate_own(forecast, board, bet, "fanduel").judgment
    with pytest.raises(ValueError, match="no current price"):
        rate_own(forecast, board, bet, "bet365")
    with pytest.raises(ValueError, match="not expected to play"):
        rate_own(forecast, Board({}, {}, set()), Bet(bet.game_id, bet.market, bet.side, 9.5, 999),
                 "bet365", price=2.0)  # fmt: skip


def test_nothing_is_recommended_before_last_nights_games_arrive(tmp_path):
    save(tmp_path, league(), DAY)
    late = tonight.forecast(tmp_path, [2026], DAY, tonight.News(known=True), days_behind=1)
    bet = Bet(late.games.item(0, "game_id"), Market.TOTAL, Side.OVER, 200.5)
    assert any("last night" in problem for problem in judge(late, bet).problems)


def test_game_lines_move_together():
    lines = {
        market: Bet(1, market, Side.HOME if market is Market.MONEYLINE else Side.OVER, line)
        for market, line in ((Market.MONEYLINE, None), (Market.TOTAL, 220.5),
                             (Market.HOME_TOTAL, 112.5), (Market.AWAY_TOTAL, 108.5))
    }  # fmt: skip
    win, total, home, away = lines.values()
    assert together(win, total) == pytest.approx(0.25)
    assert together(home, total) > together(home, win) > 0.25 > together(away, win)
    # Measured on past games: 0.78 with the total and 0.20 between the two teams.
    assert link(home, total, HOMES) == pytest.approx(0.78, abs=0.05)
    assert link(home, away, HOMES) == pytest.approx(0.20, abs=0.12)
    assert together(POINTS, home) > together(POINTS, away)
    with pytest.raises(ValueError, match="same result"):
        link(home, replace(home, line=110.5), HOMES)


def test_a_double_double_is_not_mixed_with_its_own_parts():
    double = Bet(1, Market.DOUBLE_DOUBLE, Side.OVER, 0.5, 11)
    with pytest.raises(ValueError, match="cannot be rated together"):
        link(double, POINTS, HOMES)
    assert abs(link(double, replace(POINTS, player_id=12), HOMES)) < 0.1


def test_team_totals_and_double_doubles_are_judged(forecast):
    game = forecast.games.item(0, "game_id")
    home, away, total = (
        judge(forecast, Bet(game, market, Side.OVER, 110.5)).expected
        for market in (Market.HOME_TOTAL, Market.AWAY_TOTAL, Market.TOTAL)
    )
    assert home + away == pytest.approx(total)
    row = forecast.players.row(0, named=True)
    yes, no = (
        judge(forecast, Bet(row["game_id"], Market.DOUBLE_DOUBLE, side, 0.5, row["player_id"]))
        for side in (Side.OVER, Side.UNDER)
    )
    assert yes.chance + no.chance == pytest.approx(1) and yes.chance == pytest.approx(yes.expected)
    with pytest.raises(ValueError, match="no line"):
        judge(forecast, Bet(row["game_id"], Market.DOUBLE_DOUBLE, Side.OVER, 1.5, row["player_id"]))


def test_the_first_game_back_is_held_back(forecast):
    away = forecast.players.with_columns(x_days_off=pl.lit(20.0))
    row = away.row(0, named=True)
    bet = Bet(row["game_id"], Market.POINTS, Side.OVER, 10.5, row["player_id"])
    words = "first game back after a long absence"
    assert words not in judge(forecast, bet).problems
    assert words in judge(replace(forecast, players=away, known={}, judged={}), bet).problems
