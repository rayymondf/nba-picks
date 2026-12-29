"""The "?" texts must say what the rules really are."""

import inspect
import re
from pathlib import Path

import nba_picks.service
from nba_picks.model.factors import GROUPS
from nba_picks.rating import both, score
from nba_picks.rating.judge import GAME_FACTORS, LONG_ABSENCE, MIN_GAMES, MIN_MINUTES
from nba_picks.rating.picks import LINES_APART
from nba_picks.service.api import newest
from nba_picks.tracking.pairs import LATER, WORTH_IT

WEB = Path(nba_picks.service.__file__).parent / "web"
HELP = (WEB / "help.js").read_text(encoding="utf-8")


def text(term):
    found = re.search(rf"^  {term}: (.*?\]),?$(?=\n  \w+: |\n\}};)", HELP, re.S | re.M)
    assert found, term
    return found[1]


def test_the_rules_are_the_real_ones():
    rules = text("rules")
    assert f"within {score.PICK_WITHIN.total_seconds() / 3600:.0f} hours" in rules
    assert f"under {score.MAX_AGE_MINUTES:.0f} minutes" in rules
    assert f"at least {score.MIN_CHANCE:.0%} of the time" in rules
    assert f"at most {score.MAX_CHANCE:.0%}" in rules
    assert f"realistic return is at least {score.MIN_RETURN:.0%}" in rules
    assert f"at least {score.MIN_OTHERS} other sportsbooks have a line close" in rules
    assert {market.value for market in score.PROVEN} == {
        f"player_{stat}" for stat in ("points", "rebounds", "assists")
    }
    assert "points, rebounds or assists" in rules
    assert f"after {LONG_ABSENCE} days or more" in rules
    assert f"within {100 * score.MAX_MARKET_GAP:.0f} points" in rules
    assert f"at least {MIN_GAMES} games" in rules
    assert f"at least {MIN_MINUTES:.0f} minutes" in rules
    parlays = text("parlays")
    assert f"at least {score.MIN_PARLAY_RETURN:.0%}" in parlays
    assert f"at least {score.MIN_PARLAY_CHANCE:.0%} of the time" in parlays
    assert f"{score.MAX_LEGS} legs at most" in parlays
    assert f"{score.OUR_SAY:.0%} of the way" in text("chance")
    assert f"{1 - score.OUR_SAY:.0%} what the other sources think and {score.OUR_SAY:.0%}" in text(
        "chances"
    )
    assert f"up to {LINES_APART:.0f} away" in text("chance")
    assert f"at least {score.MIN_RETURN:.0%}" in text("worth")


def test_the_screens_use_the_real_limits():
    picks = (WEB / "picks.js").read_text(encoding="utf-8")
    assert f"const LIKELIEST = {score.MAX_CHANCE};" in picks
    assert f"const WITHIN = {score.PICK_WITHIN.total_seconds() / 3600:.0f} * 3600 * 1000;" in picks
    pairs = (WEB / "both.js").read_text(encoding="utf-8")
    assert f"const CLOSEST = {both.LEAST};" in pairs
    assert f"in the last {both.MAX_AGE_MINUTES:.0f} minutes" in text("both")
    assert f"or {both.MAX_AGE_EARLY:.0f} when the game is more than 6 hours away" in text("both")
    assert f'const SECOND = "{both.WITH_LISTS}";' in pairs
    assert f"at least {WORTH_IT:.0%} when" in text("pairs")
    assert f"about {LATER.total_seconds() / 60:.0f} minutes later" in text("pairs")
    assert f"Only prices of {both.BOOST_FROM:.2f} or more" in text("boost")
    assert f"pays {both.boosted(1.9, 0.3):.2f}" in text("boost")
    default = inspect.signature(newest).parameters["count"].default
    assert f"const LISTED = {default};" in (WEB / "app.js").read_text(encoding="utf-8")


def test_the_score_adds_up():
    full = score._score(1.0, 1.0)[2]
    words = text("score")
    for points in full.values():
        assert f"{points:.0f}" in words
    (a, _), (b, _), (c, _) = score.GRADES
    assert f"A is {a} or more, B is {b}, C is {c}." in words


def test_every_factor_is_explained():
    details = (WEB / "details.js").read_text(encoding="utf-8")
    for name in ("Recent form", *GROUPS, *GAME_FACTORS):
        assert f'"{name}": "' in details


def test_every_question_mark_has_an_answer():
    asked = {
        term
        for file in WEB.glob("*.js")
        for term in re.findall(r'\bhelp\("(\w+)"\)', file.read_text(encoding="utf-8"))
    }
    assert asked
    for term in asked:
        assert text(term)


def test_every_rule_on_trial_is_described():
    results = (WEB / "results.js").read_text(encoding="utf-8")
    for name in score.RULES_ON_TRIAL.values():
        assert f'"{name}": "' in results
