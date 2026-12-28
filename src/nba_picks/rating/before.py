"""The way picks were chosen until December 28, 2026, kept only to compare the new way with it.

It started from our own chance and used the sportsbooks' prices only to hold bets back. Remove
this file once live results have shown which way is better, see docs/PLAN.md.
"""

from scipy.special import expit, logit

from nba_picks.odds.models import PLAYER_MARKETS, Market
from nba_picks.rating.judge import Judgment
from nba_picks.rating.score import MAX_AGE_MINUTES, MAX_GAME_GAP, MAX_PAYBACK, Offer, value_of

SHARE = 0.39  # of our disagreement with the sportsbooks that had proved right


def was_a_pick(market: Market, judgment: Judgment, offer: Offer) -> bool:
    market_chance, push = offer.market_chance, judgment.push
    if market not in PLAYER_MARKETS or judgment.problems or market_chance is None:
        return False
    ours = judgment.chance / (1 - push)
    books, own = (logit(min(0.999, max(0.001, each))) for each in (market_chance, ours))
    realistic = float(expit(books + SHARE * (own - books))) * (1 - push)
    effects = [factor.effect for factor in judgment.factors]
    return (
        value_of(realistic, push, offer.price) >= 0.02
        and value_of(judgment.chance, push, offer.price) >= 0.03
        and value_of(judgment.cautious, push, offer.price) >= 0
        and judgment.chance >= 0.40
        and sum(effect >= 0.01 for effect in effects) >= 2
        and not any(effect <= -0.03 for effect in effects)
        and abs(ours - market_chance) <= 0.12
        and offer.others >= 1
        and offer.game_gap <= MAX_GAME_GAP
        and offer.price * market_chance <= MAX_PAYBACK
        and (offer.age_minutes or 0) <= MAX_AGE_MINUTES
    )
