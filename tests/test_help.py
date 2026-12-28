"""The "?" texts must say what the rules really are."""

import re
from pathlib import Path

import nba_picks.service
from nba_picks.model.factors import GROUPS
from nba_picks.rating import score
from nba_picks.rating.judge import GAME_FACTORS, LONG_ABSENCE, MIN_GAMES, MIN_MINUTES

WEB = Path(nba_picks.service.__file__).parent / "web"
HELP = (WEB / "help.js").read_text(encoding="utf-8")


def text(term):
    found = re.search(rf"^  {term}: (.*?\]),?$(?=\n  \w+: |\n\}};)", HELP, re.S | re.M)
    assert found, term
    return found[1]


def test_the_rules_are_the_real_ones():
    rules = text("rules")
    assert f"under {score.MAX_AGE_MINUTES:.0f} minutes" in rules
    assert f"at least {score.MIN_VALUE:.0%} more" in rules
    assert f"at least {score.MIN_CHANCE:.0%} of the time" in rules
    assert f"realistic return is at least {score.MIN_REALISTIC:.0%}" in rules
    assert f"after {LONG_ABSENCE} days or more" in rules
    assert f"within {100 * score.MAX_MARKET_GAP:.0f} points" in rules
    assert f"at least {MIN_GAMES} games" in rules
    assert f"at least {MIN_MINUTES:.0f} minutes" in rules
    parlays = text("parlays")
    assert f"at least {score.MIN_PARLAY_VALUE:.0%}" in parlays
    assert f"{score.MAX_LEGS} legs at most" in parlays


def test_the_score_adds_up():
    full = score._parts(1, 1, 1, 0, 0)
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
