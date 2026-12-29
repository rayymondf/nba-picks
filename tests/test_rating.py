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
from nba_picks.rating.before import was_a_pick
from nba_picks.rating.board import OPPOSITE, Board, compare, read_board, read_next
from nba_picks.rating.both import (
    MAX_AGE_EARLY,
    MAX_AGE_MINUTES,
    boosted,
    find_pairs,
    is_far_above,
    turn_bonus_into_cash,
)
from nba_picks.rating.judge import STAT_OF, Bet, Factor, Judgment, judge
from nba_picks.rating.picks import (
    _together,
    check_against_others,
    opinions,
    rate_board,
    rate_own,
    top_parlays,
    top_picks,
    uncounted,
)
from nba_picks.rating.score import (
    MAX_GAME_GAP,
    MIN_RETURN,
    OUR_SAY,
    Leg,
    Offer,
    joint_chance,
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


def offer(price=1.8, others_chance=0.57, **changes):
    values = {"book": "fanduel", "price": price, "age_minutes": 1, "others": 3,
              "others_chance": others_chance, "best_price": price,
              "market_chance": others_chance}  # fmt: skip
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


def test_the_other_sportsbooks_decide_most_of_the_chance():
    rating = rate(Market.POINTS, judged(0.62), offer(others_chance=0.57))
    assert 0.57 < rating.chance < 0.595  # a fifth of the way to ours
    assert rating.realistic == pytest.approx(rating.chance * 1.8 - 1)
    assert rating.value == pytest.approx(0.62 * 1.8 - 1)  # if only ours is right
    assert joint_chance(judged(0.5), offer(others_chance=0.5)) == pytest.approx(0.5)
    tied = joint_chance(judged(0.45, push=0.1), offer(others_chance=0.5))
    assert tied == pytest.approx(0.45)
    assert OUR_SAY == 0.2


def test_a_bet_nobody_else_prices_is_never_a_pick():
    rating = rate(Market.POINTS, judged(), offer(others_chance=None, others=0))
    assert rating.realistic is None and rating.worth_from is None
    assert rating.chance == 0.62 and rating.score < 30
    assert not rating.recommended and rating.stake == 0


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
        (judged(), offer(1.74), "return is too small"),
        (judged(), offer(1.6), "price is too low"),
        (judged(0.33), offer(3.4, 0.31), "It wins 31."),
        (judged(), offer(age_minutes=6), "the price is old"),
        (judged(), offer(others=1), "only one other source"),
        (judged(), offer(others_chance=None), "nobody confirms this price"),
        (judged(0.70), offer(), "more than 12 points"),
        (judged(), offer(game_gap=0.21), "wait for the lineups"),
        (judged(), offer(2.3), "looks like a mistake"),
        (judged(problems=["he is listed as questionable"]), offer(), "questionable"),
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
        (judged(), offer(others=1), "Two other sportsbooks"),
        (judged(), offer(game_gap=0.21), "Same view of the game"),
        (judged(0.70), offer(), "Within 12 points"),
        (judged(), offer(others=1, game_gap=0.21), None),  # two rules
        (judged(), offer(1.74), "Realistic return"),
        (judged(), offer(early=True), "Last 6 hours"),
        (judged(), offer(1.6), None),  # nearly every bet loses this much
        (judged(), offer(age_minutes=6), None),  # says nothing about the bet itself
    ],
)  # fmt: skip
def test_a_bet_held_back_by_one_rule_names_it(judgment, price, rule):
    assert rate(Market.POINTS, judgment, price).held_back_by == rule


def test_every_rule_on_trial_is_a_real_message():
    code = "".join(inspect.getsource(module) for module in (judging, scoring))
    for words in scoring.RULES_ON_TRIAL.keys() - {scoring.TOO_SMALL, scoring.EARLY}:
        assert code.count(words) >= 2  # in the list, and where the problem is written


def test_a_good_bet_is_recommended_with_a_small_stake():
    rating = rate(Market.POINTS, judged(), offer())
    assert rating.recommended
    assert rating.stake == 0.01  # quarter Kelly would be more, so the cap applies


@pytest.mark.parametrize("push", [0.0, 0.08])
def test_the_lowest_price_worth_taking(push):
    opinion = judged(0.55, push=push)
    worth = rate(Market.POINTS, opinion, offer(1.5)).worth_from
    enough = rate(Market.POINTS, opinion, offer(worth + 0.001))
    too_low = rate(Market.POINTS, opinion, offer(worth - 0.001))
    assert enough.realistic > MIN_RETURN > too_low.realistic
    assert enough.recommended and not too_low.recommended
    assert enough.worth_from == pytest.approx(worth)


def test_each_other_kind_of_bet_says_how_its_own_test_went() -> None:
    def why(market: Market) -> str:
        return " ".join(rate(market, judged(), offer()).broken)

    assert "on threes returned +5.3% and +3.9%" in why(Market.THREES)
    assert "on combined stats returned +7.8%" in why(Market.POINTS_REBOUNDS)
    assert "not have enough past prices" in why(Market.TURNOVERS)
    assert why(Market.POINTS) == ""


@pytest.mark.parametrize("market", [Market.SPREAD, Market.THREES, Market.POINTS_REBOUNDS])
def test_bets_without_proof_are_followed_but_never_picked(market):
    rating = rate(market, judged(), offer())
    assert not rating.recommended and rating.tracked and rating.held_back_by is None
    assert not rate(market, judged(), offer(1.71)).tracked


def test_a_good_price_on_a_very_likely_bet_is_followed_but_not_picked():
    likely = rate(Market.POINTS, judged(0.74), offer(1.5, 0.73))
    assert likely.realistic > MIN_RETURN and not likely.recommended
    assert likely.held_back_by == "70% chance"
    assert rate(Market.POINTS, judged(0.69), offer(1.55, 0.69)).recommended


def test_the_score_follows_the_return_first():
    base = rate(Market.POINTS, judged(), offer())
    assert rate(Market.POINTS, judged(), offer(1.75)).score < base.score
    safer = rate(Market.POINTS, judged(0.72), offer(1.5, 0.69))
    assert safer.parts["Chance of winning"] > base.parts["Chance of winning"]
    best = [rate(Market.POINTS, judged(0.75), offer(price, 0.72)).score for price in (1.46, 1.6)]
    assert best[0] < best[1] == 100  # +6% is not yet as good as it gets
    worst = rate(Market.POINTS, judged(0.41), offer(2.57, 0.405))
    assert worst.recommended and worst.grade != "D"  # nothing that passes is a D


def test_the_old_way_to_pick_still_works():
    assert was_a_pick(Market.POINTS, judged(), offer())
    assert was_a_pick(Market.THREES, judged(), offer())  # it did not mind which stat
    for judgment, price in (
        (judged(factors=[Factor("Pace", 0.05)]), offer()),
        (judged(factors=[*GOOD, Factor("Rest", -0.03)]), offer()),
        (judged(cautious=0.54), offer()),
        (judged(0.58, 0.57), offer(1.76, 0.55)),
        (judged(), offer(others=0)),
        (judged(), offer(game_gap=0.21)),
    ):
        assert not was_a_pick(Market.POINTS, judgment, price)
    assert not was_a_pick(Market.SPREAD, judged(), offer())


def test_a_tie_returns_the_stake():
    rating = rate(Market.POINTS, judged(0.5, 0.5, push=0.1), offer(2.0))
    assert rating.value == pytest.approx(0.1)


def leg(
    game, judgment=None, player=None, market=Market.POINTS, side=Side.OVER, home=True, **changes
):
    return Leg(
        Bet(game, market, side, 20.5, player or game),
        judgment or judged(0.70, 0.68),
        offer(1.6, 0.65, **changes),
        home,
    )


def test_parlay_multiplies_legs_from_different_games():
    rating = rate_parlay([leg(1), leg(2)])
    single = rate(Market.POINTS, leg(1).judgment, leg(1).offer)
    assert rating.chance == pytest.approx(single.chance**2)
    assert rating.realistic == pytest.approx(single.chance**2 * 2.56 - 1)
    assert rating.value == pytest.approx(0.49 * 2.56 - 1)
    assert rating.recommended
    typed = rate_parlay([leg(1), leg(2)], price=2.0)
    assert typed.value == pytest.approx(0.49 * 2.0 - 1)
    assert not typed.recommended
    assert typed.worth_from == pytest.approx(1.05 / single.chance**2)


def test_parlay_leg_that_ties_drops_out():
    tied = judged(0.5, 0.5, push=0.1)
    rating = rate_parlay([leg(1, tied), leg(2)])
    assert rating.value == pytest.approx((0.5 * 1.6 + 0.1) * (0.7 * 1.6) - 1)


def test_a_parlay_needs_others_to_check_every_leg():
    alone = Leg(leg(2).bet, judged(0.7), offer(1.6, None, others=0), True)
    rating = rate_parlay([leg(1), alone])
    assert rating.realistic is None and rating.worth_from is None and not rating.recommended
    assert rating.chance == pytest.approx(0.49)


def test_same_game_parlay_uses_the_link_and_the_whole_price():
    points, threes = leg(1), leg(1, market=Market.THREES)
    with pytest.raises(ValueError, match="type the price"):
        rate_parlay([points, threes])
    rating = rate_parlay([points, threes], price=2.0)
    assert rating.value > 0.49 * 2.0 - 1 + 0.1
    assert rating.value < 0.70 * 2.0 - 1  # never likelier than its least likely leg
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


def test_a_player_whom_a_book_spells_differently_is_known_by_the_feeds_number(forecast, tmp_path):
    connection = database.connect(tmp_path / "test.db")
    player, _ = board_with(connection, forecast, [("fanduel", Side.OVER, 9.5, 100, None)])
    _, board = board_with(connection, forecast, [("bet99", Side.OVER, 9.5, 100, "Other Spelling")])
    assert board.unmatched == {"Other Spelling"}
    connection.execute("UPDATE odds_quotes SET player_id = 'nba:1'")
    board = read_board(connection, forecast, NOW + timedelta(minutes=2))
    assert not board.unmatched
    assert board.lines == {
        (board.lines.copy().popitem()[0][0], Market.POINTS, player["player_id"]): [9.5]
    }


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
    ours = judged(chance=0.80, cautious=0.78)
    assert "looks like a mistake" in "".join(rate(Market.POINTS, ours, offers["fanduel"]).broken)
    typed = Offer("bet365", 1.80, others=3, others_chance=0.77)
    # It could be a boosted price.
    assert "looks like a mistake" not in "".join(rate(Market.POINTS, ours, typed).broken)


def test_exchanges_have_most_of_the_say_just_before_a_game():
    known = {"novig": 0.4, "kalshi": 0.2, "fanduel": -0.1, "betmgm": -0.3}
    assert _together(known, by_exchanges=True) == pytest.approx(0.8 * 0.3 + 0.2 * -0.2)
    assert _together(known, by_exchanges=False) == pytest.approx(0.05)
    assert _together({"novig": 0.4, "fanduel": 0.0}, by_exchanges=True) == pytest.approx(0.2)
    assert _together({"novig": 0.4, "kalshi": 0.2}, by_exchanges=True) == pytest.approx(0.3)


@pytest.mark.parametrize(("before", "early"), [(7, True), (5, False)])
def test_a_game_is_picked_in_its_last_hours_only(connection, forecast, before, early):
    prices = [(book, side, 9.5, 100, None) for book in ("fanduel", "betmgm", "bet99")
              for side in (Side.OVER, Side.UNDER)]  # fmt: skip
    _, board = board_with(connection, forecast, prices)
    board = replace(board, now=NOW + timedelta(hours=3 - before))
    (first, *_) = rate_board(forecast, board)["fanduel"]
    assert (scoring.EARLY in first.rating.broken) == early


def test_board_groups_books_and_removes_their_margin(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 9.5, -110, None), ("fanduel", Side.UNDER, 9.5, -110, None),
         ("betmgm", Side.OVER, 9.5, 100, None), ("fanduel", Side.OVER, 3.5, -110, "Nobody Known")],
    )  # fmt: skip
    offers = board.offers[
        Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    ]
    # The other one has no price for the under, so its margin is not known.
    assert (offers["fanduel"].others, offers["fanduel"].others_chance) == (0, None)
    assert (offers["betmgm"].others, offers["betmgm"].others_chance) == (1, pytest.approx(0.5))
    assert offers["fanduel"].best_price == 2.0
    assert offers["fanduel"].market_chance == pytest.approx(0.5)
    assert offers["fanduel"].age_minutes == pytest.approx(2)
    assert board.unmatched == {"Nobody Known"}
    rated = rate_board(forecast, board)
    assert set(rated) == {"fanduel", "betmgm"}
    best = top_picks(rated["fanduel"])
    assert len({pick.bet.player_id for pick in best}) == len(best)
    assert top_parlays(best) == []


def test_two_prices_that_cannot_belong_together_say_nothing(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("novig", Side.OVER, 9.5, -300, None), ("novig", Side.UNDER, 9.5, -300, None),
         ("fanduel", Side.OVER, 9.5, 100, None)],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    assert board.offers[bet]["novig"].fair is None
    assert board.offers[bet]["fanduel"].others == 0


@pytest.mark.parametrize(("book", "trusted"), [("prophetx", False), ("bet99", True)])
def test_a_leftover_price_at_an_exchange_is_no_opinion(connection, forecast, book, trusted):
    """ProphetX once had 1.01 on an over nobody traded, and the app called it a 97% chance."""
    player, board = board_with(
        connection, forecast,
        [(book, Side.OVER, 9.5, -5000, None), (book, Side.UNDER, 9.5, 550, None),
         ("fanduel", Side.OVER, 9.5, -490, None)],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    offer = check_against_others(forecast, board, bet, board.offers[bet])["fanduel"]
    assert offer.judges == ((book,) if trusted else ())
    rating = rate(Market.POINTS, judge(forecast, bet), offer)
    assert (rating.realistic is not None) == trusted


def test_a_book_is_compared_with_the_average_of_the_others():
    fair = {"a": (0.50, 1), "b": (0.54, 2), "c": (0.58, 1), "old": (0.90, 30)}
    offers = {
        book: Offer(book, 1.9, age_minutes=age, fair=chance) for book, (chance, age) in fair.items()
    }
    found = compare(offers["a"], [offers[book] for book in ("b", "c", "old")])
    assert (found.others, found.others_chance) == (2, pytest.approx(0.56))
    alone = compare(offers["a"], [Offer("d", 1.9, 1)])  # priced on one side only
    assert (alone.others, alone.others_chance) == (0, None)


def test_lines_close_by_count_too(connection, forecast):
    game = forecast.schedule.item(0, "game_id")
    row = forecast.players.filter(forecast.players["game_id"] == game).row(0, named=True)
    near = int(row["expected_pts"]) + 0.5
    even = [
        (book, side, line, -110, None)
        for book, line in (("fanduel", near + 1), ("betmgm", near), ("draftkings", near),
                           ("betrivers", near + 5))
        for side in (Side.OVER, Side.UNDER)
    ]  # fmt: skip
    player, board = board_with(connection, forecast, even)

    def checked(book, side, line):
        bet = Bet(player["game_id"], Market.POINTS, side, line, player["player_id"])
        return check_against_others(forecast, board, bet, board.offers[bet])[book]

    over, under = (checked("fanduel", side, near + 1) for side in (Side.OVER, Side.UNDER))
    assert over.others == under.others == 2  # betrivers is too far away
    # Even at one line is less than even at a higher one.
    assert 0.3 < over.others_chance < 0.5
    assert over.others_chance + under.others_chance == pytest.approx(1)
    assert checked("betmgm", Side.OVER, near).others_chance > 0.5


def test_the_same_line_is_taken_as_it_is(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 9.5, 100, None), ("betmgm", Side.OVER, 9.5, -150, None),
         ("betmgm", Side.UNDER, 9.5, 120, None)],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    [pick] = rate_board(forecast, board)["fanduel"]
    assert pick.offer.others_chance == pytest.approx(board.offers[bet]["betmgm"].fair)


def test_everybody_in_the_chance_is_named_with_what_he_thinks(connection, forecast):
    game = forecast.schedule.item(0, "game_id")
    row = forecast.players.filter(forecast.players["game_id"] == game).row(0, named=True)
    near = int(row["expected_pts"]) + 0.5
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, near, 100, None)]
        + [(book, side, line, price, None)
           for book, line in (("betmgm", near), ("draftkings", near + 1), ("polymarket_us", near))
           for side, price in ((Side.OVER, -110), (Side.UNDER, -110))],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, near, player["player_id"])
    pick = rate_own(forecast, board, bet, "fanduel")
    found = opinions(forecast, board, pick)
    # Even at a higher line is more than even here. Polymarket has no say, so it is not named.
    names = [(each.book, each.line) for each in found]
    assert names == [("draftkings", near + 1), ("betmgm", near)]
    assert found[1].chance == pytest.approx(0.5)
    assert found[1].chance < pick.offer.others_chance < found[0].chance
    assert pick.offer.others == 2


def test_those_that_sell_the_same_bet_but_do_not_count_are_named(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 9.5, 100, None), ("betmgm", Side.OVER, 9.5, -110, None),
         ("betmgm", Side.UNDER, 9.5, -110, None), ("thescorebet", Side.OVER, 9.5, -120, None),
         ("novig", Side.OVER, 9.5, -300, None), ("novig", Side.UNDER, 9.5, -105, None),
         ("polymarket_us", Side.OVER, 9.5, -115, None),
         ("polymarket_us", Side.UNDER, 9.5, -105, None)],
    )  # fmt: skip
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    pick = rate_own(forecast, board, bet, "fanduel")
    assert pick.offer.judges == ("betmgm",)
    why = {each.book: each.why for each in uncounted(board, pick)}
    assert set(why) == {"thescorebet", "novig", "polymarket_us"}
    assert "only one side" in why["thescorebet"]
    assert "cost too much" in why["novig"]


def test_fifteen_games_are_enough_when_they_come_out_a_hair_below(forecast, monkeypatch):
    (game, person), (at, row) = next(iter(forecast.people.items()))

    def problems(games, line):  # another line each time, because an answer is remembered
        monkeypatch.setitem(forecast.people, (game, person), (at, {**row, "x_games": games}))
        bet = Bet(game, Market.POINTS, Side.OVER, line, person)
        return " ".join(judge(forecast, bet).problems)

    assert "too little about him" not in problems(judging.MIN_GAMES - 8e-8, 31.5)
    assert "too little about him" in problems(judging.MIN_GAMES - 1, 32.5)


def test_a_source_without_a_say_confirms_nothing(connection, forecast):
    player, board = board_with(
        connection, forecast,
        [("fanduel", Side.OVER, 9.5, 100, None), ("polymarket_us", Side.OVER, 9.5, -150, None),
         ("polymarket_us", Side.UNDER, 9.5, 130, None)],
    )  # fmt: skip
    [pick] = [each for each in rate_board(forecast, board)["fanduel"] if each.bet.line == 9.5]
    assert (pick.offer.others, pick.offer.others_chance) == (0, None)
    assert pick.rating.chance == pick.judgment.chance


def test_own_bet_uses_the_typed_price_or_the_feed(connection, forecast):
    player, board = board_with(connection, forecast, [("fanduel", Side.OVER, 9.5, -110, None)])
    bet = Bet(player["game_id"], Market.POINTS, Side.OVER, 9.5, player["player_id"])
    assert rate_own(forecast, board, bet, "fanduel").offer.price == pytest.approx(1.909, abs=0.001)
    typed = rate_own(forecast, board, bet, "bet365", price=2.1)
    assert (typed.offer.price, typed.offer.best_price, typed.offer.others) == (2.1, 2.1, 0)
    assert typed.judgment == rate_own(forecast, board, bet, "fanduel").judgment
    with pytest.raises(ValueError, match="no current price"):
        rate_own(forecast, board, bet, "bet365")
    with pytest.raises(ValueError, match="not expected to play"):
        rate_own(forecast, Board({}, {}, set(), NOW),
                 Bet(bet.game_id, bet.market, bet.side, 9.5, 999),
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
    words = "his first game back after a long absence. Players usually play less in it"
    assert words not in judge(forecast, bet).problems
    assert words in judge(replace(forecast, players=away, known={}, judged={}), bet).problems


def test_the_over_here_and_the_under_there(connection, forecast):
    prices = [
        ("fanduel", Side.OVER, 9.5, 124, None), ("fanduel", Side.UNDER, 9.5, -160, None),
        ("bet99", Side.OVER, 9.5, -140, None), ("bet99", Side.UNDER, 9.5, -105, None),
        ("draftkings", Side.OVER, 8.5, -102, None), ("draftkings", Side.UNDER, 8.5, -120, None),
        ("novig", Side.UNDER, 9.5, 150, None),
    ]  # fmt: skip
    _, board = board_with(connection, forecast, prices)
    best, *others = find_pairs(board, NOW)
    assert (best.over.offer.book, best.under.offer.book) == ("fanduel", "bet99")
    over, under = best.over.offer.price, best.under.offer.price
    back = 1 + best.profit
    assert back / over + back / under == pytest.approx(1)  # both stakes together cost a dollar
    assert best.over.since == NOW
    # An over of 8.5 and an under of 9.5 can both win. The other way round both can lose.
    assert [(p.over.offer.book, p.under.offer.book) for p in others] == [("draftkings", "bet99")]


def test_an_old_price_or_a_started_game_is_no_pair(connection, forecast):
    prices = [("fanduel", Side.OVER, 9.5, 124, None), ("bet99", Side.UNDER, 9.5, -105, None)]
    _, board = board_with(connection, forecast, prices)
    late = NOW + timedelta(minutes=MAX_AGE_MINUTES)
    assert find_pairs(board, late)
    assert find_pairs(read_board(connection, forecast, late), late)
    # At night the same board stays for an hour.
    assert not find_pairs(board, late + timedelta(seconds=1))
    starts = {key: replace(each, commence_time=late) for key, each in board.origins.items()}
    assert not find_pairs(replace(board, origins=starts), late)


def test_long_before_a_game_a_price_may_be_a_little_older(connection, forecast):
    prices = [("fanduel", Side.OVER, 9.5, 124, None), ("bet99", Side.UNDER, 9.5, -105, None)]
    _, board = board_with(connection, forecast, prices)
    later = NOW + timedelta(minutes=MAX_AGE_EARLY)
    assert not find_pairs(board, later)
    early = NOW + timedelta(hours=8)
    board = replace(
        board, origins={k: replace(o, commence_time=early) for k, o in board.origins.items()}
    )
    assert find_pairs(board, later)
    assert not find_pairs(board, later + timedelta(seconds=1))


def with_lists(connection, forecast, prices, lists):
    """A board on which some sportsbooks also sell an over without its under, such as 10+."""
    player, _ = board_with(connection, forecast, prices)
    game = forecast.schedule.row(0, named=True)
    rows = [
        quote(
            event_id="1", home_team=game["home_name"], away_team=game["away_name"], book=book,
            market=Market.POINTS, side=side, player=player["player_name"], line=line,
            american=american, seen_at=NOW, commence_time=NOW + timedelta(hours=3), extra=True,
        )
        for book, side, line, american in lists
    ]  # fmt: skip
    database.save_extras(connection, database.Poll(quotes=rows), NOW)
    return read_board(connection, forecast, NOW + timedelta(minutes=2))


def test_an_over_from_a_list_counts_only_with_bet99(connection, forecast):
    prices = [
        (book, side, 9.5, -115, None)
        for book in ("bet99", "draftkings")
        for side in (Side.OVER, Side.UNDER)
    ]
    board = with_lists(connection, forecast, prices, [("fanduel", Side.OVER, 9.5, 120)])
    [pair] = find_pairs(board, NOW)
    assert (pair.over.offer.book, pair.under.offer.book) == ("fanduel", "bet99")
    assert pair.over.since == NOW
    assert not find_pairs(board, NOW, 0.05, "fanduel")  # a boost was tested on main lines only
    # With its under beside it, it is an ordinary extra line, and those were never tested.
    both = [("fanduel", Side.OVER, 9.5, 120), ("fanduel", Side.UNDER, 9.5, -160)]
    assert not find_pairs(with_lists(connection, forecast, prices, both), NOW)


def test_a_bonus_bet_becomes_cash(connection, forecast):
    prices = [
        ("fanduel", Side.OVER, 9.5, 100, None), ("fanduel", Side.UNDER, 9.5, -120, None),
        ("draftkings", Side.OVER, 9.5, -110, None), ("draftkings", Side.UNDER, 9.5, -110, None),
    ]  # fmt: skip
    board = with_lists(connection, forecast, prices, [("fanduel", Side.OVER, 9.5, 100)])
    [best] = turn_bonus_into_cash(board, NOW, "fanduel")  # one a player and stat
    assert (best.over.offer.book, best.under.offer.book) == ("fanduel", "draftkings")
    # A $100 bonus bet at 2.00 brings $100 or nothing. $52.38 at 1.91 on the other side brings
    # $100 too, so $47.62 is left either way.
    hedge = 100 / best.under.offer.price
    assert best.kept("fanduel") == pytest.approx((100 - hedge) / 100)
    assert best.kept("fanduel") == pytest.approx(0.476, abs=0.001)
    assert not turn_bonus_into_cash(board, NOW, "bet99")


def test_a_bonus_bet_on_the_winner_of_a_game(connection, forecast):
    game = forecast.schedule.row(0, named=True)
    rows = [
        quote(
            event_id="1", home_team=game["home_name"], away_team=game["away_name"], book=book,
            market=Market.MONEYLINE, side=side, player="", line=None, american=american,
            seen_at=NOW, commence_time=NOW + timedelta(hours=3),
        )
        for book in ("fanduel", "draftkings")
        for side, american in ((Side.HOME, -250), (Side.AWAY, 210))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), NOW)
    [best] = turn_bonus_into_cash(read_board(connection, forecast, NOW), NOW, "fanduel")
    assert best.under.offer.book == "fanduel"  # the underdog, who pays more
    assert best.kept("fanduel") == pytest.approx(2.1 * 0.4 / 1.4)


def test_the_day_after_needs_no_forecast(connection, forecast):
    schedule = forecast.schedule.head(1)
    game = schedule.row(0, named=True)
    roster = pl.DataFrame(
        {"player_id": [1, 2], "player_name": ["Next Star", "Elsewhere"],
         "team_id": [game["away_id"], -1]}
    )  # fmt: skip
    tip = NOW + timedelta(days=1, hours=3)
    rows = [
        quote(
            event_id="9", home_team=game["home_name"], away_team=game["away_name"], book=book,
            player="Next Star", side=side, line=9.5, american=american, seen_at=NOW,
            commence_time=tip,
        )
        for book, side, american in (("fanduel", Side.OVER, 124), ("bet99", Side.UNDER, -105))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), NOW)
    later = read_next(connection, forecast.day + timedelta(days=1), schedule, roster, NOW)
    assert later.names == {1: "Next Star"}
    [pair] = find_pairs(later.board, NOW)
    assert pair.over.bet.player_id == 1
    assert not find_pairs(read_board(connection, forecast, NOW), NOW)


def test_a_game_bet_shows_what_the_others_think(connection, forecast):
    game = forecast.schedule.row(0, named=True)
    rows = [
        quote(
            event_id="1", home_team=game["home_name"], away_team=game["away_name"], book=book,
            market=Market.MONEYLINE, side=side, player="", line=None, american=american,
            seen_at=NOW, commence_time=NOW + timedelta(hours=3),
        )
        for book in ("fanduel", "draftkings", "betmgm")
        for side, american in ((Side.HOME, -110), (Side.AWAY, -110))
    ]  # fmt: skip
    database.save_poll(connection, database.Poll(quotes=rows), NOW)
    board = read_board(connection, forecast, NOW)
    bet = Bet(game["game_id"], Market.MONEYLINE, Side.HOME, None)
    found = opinions(forecast, board, rate_own(forecast, board, bet, "fanduel"))
    assert {each.book for each in found} == {"draftkings", "betmgm"}
    assert all(each.chance == pytest.approx(0.5) and each.line is None for each in found)


def test_a_profit_boost_makes_up_for_the_cut(connection, forecast):
    prices = [
        (book, side, 9.5, -110, None)
        for book in ("fanduel", "draftkings", "bet99")
        for side in (Side.OVER, Side.UNDER)
    ]
    _, board = board_with(connection, forecast, prices)
    assert not find_pairs(board, NOW)
    pairs = find_pairs(board, NOW, 0.3, "fanduel")
    assert len(pairs) == 4  # either side at FanDuel, the other at one of the two others
    price = 1 + 100 / 110
    for pair in pairs:
        assert "fanduel" in (pair.over.offer.book, pair.under.offer.book)
        assert pair.profit == pytest.approx(1 / (1 / boosted(price, 0.3) + 1 / price) - 1)
        assert pair.profit > 0.015


def test_a_price_far_above_the_others_is_marked(connection, forecast):
    prices = [
        ("fanduel", Side.OVER, 9.5, 140, None), ("draftkings", Side.OVER, 9.5, 110, None),
        ("betmgm", Side.OVER, 9.5, 105, None), ("bet99", Side.UNDER, 9.5, -110, None),
    ]  # fmt: skip
    _, board = board_with(connection, forecast, prices)
    marked = {p.over.offer.book: is_far_above(board, p.over) for p in find_pairs(board, NOW)}
    assert marked == {"fanduel": True, "draftkings": False, "betmgm": False}
