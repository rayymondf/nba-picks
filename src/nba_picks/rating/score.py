"""Steps 2 and 3: what does the price pay, which rules hold, and how good is the bet?

A bet is a pick when its price pays more than the other sportsbooks and our own chance together
say it is worth. The rules are listed in docs/MODEL.md, and the tests behind them in
docs/EXPERIMENTS.md.
"""

from dataclasses import dataclass
from datetime import timedelta
from math import prod

from scipy.special import expit, logit

from nba_picks.odds.models import PLAYER_MARKETS, Market
from nba_picks.odds.pricing import kelly_stake
from nba_picks.rating.judge import Bet, Judgment
from nba_picks.rating.together import chance_together

# The chance of a bet is the average of the other sportsbooks, moved this far towards ours.
# Together they did better on past prices than either of them alone.
OUR_SAY = 0.20
# On past prices, bets that promised 4% or more did about 4 points better than those of 2% to 4%.
MIN_RETURN = 0.04
# The return that earns full marks. With 6% the best bets were no longer told from good ones.
BEST_RETURN = 0.10
MIN_PARLAY_RETURN = 0.05
MIN_CHANCE = 0.40
# A price that looks good on a bet this likely was mostly a warning: on past prices these bets won
# 5 points less often than expected, while the same bets at ordinary prices won a little more often.
MAX_CHANCE = 0.70
MIN_PARLAY_CHANCE = 0.25
MIN_OTHERS = 2
MAX_AGE_MINUTES = 5.0
MAX_MARKET_GAP = 0.12
# With everyone known, our chance to win a game was further from the sportsbooks' in only 1.6% of
# 2,867 games. So a bigger gap means that somebody is out and we have not heard it yet.
MAX_GAME_GAP = 0.20
# A price that would pay this much on average, if the other books are right, is almost always a
# mistake in the feed or at the book. FanDuel once showed 76.0 for a bet others had at 1.2.
MAX_PAYBACK = 1.25
MAX_LEGS = 3
# Bets chosen earlier than this did not pay on past prices, whoever judged them.
PICK_WITHIN = timedelta(hours=6)
GRADES = ((70, "A"), (55, "B"), (35, "C"))
# The bets that did best on past prices. The others are rated and followed, not picked.
PROVEN = {Market.POINTS, Market.REBOUNDS, Market.ASSISTS}
# Game lines: past closing spreads beat the model, and its totals came out too high in the
# final test, see docs/EXPERIMENTS.md.
# Every reason starts with a few words that stand alone on a card. What follows the first full
# stop explains them.
HELD_BACK = (
    "we do not pick game lines yet. In our tests our forecast of games was not better than the "
    "sportsbooks'"
)
# What the other kinds of bets did on past prices, see "Every kind of bet" in docs/EXPERIMENTS.md.
# The return of our newest test and of the one before it.
_TESTED = {
    Market.THREES: ("threes", 5.3, 3.9),
    Market.STEALS: ("steals", 13.8, -0.9),
    Market.BLOCKS: ("blocks", 12.2, -8.7),
    Market.POINTS_REBOUNDS: ("combined stats", 7.8, 0.6),
    Market.POINTS_ASSISTS: ("combined stats", 7.8, 0.6),
    Market.REBOUNDS_ASSISTS: ("combined stats", 7.8, 0.6),
    Market.POINTS_REBOUNDS_ASSISTS: ("combined stats", 7.8, 0.6),
}


def _tested(market: Market) -> str:
    if market not in _TESTED:
        return "We do not have enough past prices to test it"
    kind, newest, before = _TESTED[market]
    return f"Our two tests on past bets on {kind} returned {newest:+}% and {before:+}%"


NOT_YET = {
    market: "we rate this kind of bet, but do not pick it yet. "
    + _tested(market)
    + ". It must do well on new nights first. Until then only points, rebounds and assists, each "
    "on its own, can be picks. It is not about this player or this line"
    for market in Market
}
ONE_SIDED = (
    "nobody confirms this price. No other source has a fresh price close to it, so the chance is "
    "only our own opinion"
)
EARLY = (
    f"it is too early. The game is more than {PICK_WITHIN // timedelta(hours=1)} hours away, "
    "and bets chosen that early did not pay on past prices"
)
TOO_SMALL = (
    f"the return is too small. We ask for at least +{MIN_RETURN:.0%} on average, to leave room for "
    "mistakes in our estimate"
)
# Words that tell which rule a problem comes from. A bet that only one of these rules holds back
# is followed too, so its results show whether the rule is worth keeping.
RULES_ON_TRIAL = {
    "only one other source confirms it": "Two other sportsbooks",
    "we disagree with the others": "Within 12 points",
    "expect a very different game": "Same view of the game",
    EARLY: "Last 6 hours",
    TOO_SMALL: "Realistic return",
    "it loses too often": "40% chance",
    "looks too good for such a likely bet": "70% chance",
    "he plays too little": "15 minutes",
    "we know too little about him": "15 games",
    "after a long absence": "Not his first game back",
    "listed as questionable": "Not questionable",
}


@dataclass(frozen=True)
class Offer:
    """A price at one sportsbook, and what other books say about the same bet."""

    book: str
    price: float  # decimal
    age_minutes: float | None = None  # None if the person typed the price in
    fair: float | None = None  # this book's own chance, without its margin
    others: int = 0  # how many other books price both sides of it, or of a line close to it
    others_chance: float | None = None  # their average chance, without their margin
    judges: tuple[str, ...] = ()  # who they are
    best_price: float | None = None  # the best price at any book
    market_chance: float | None = None  # the middle chance of all books, to compare ours with
    game_gap: float = 0.0  # for a player's bet: how far apart we are on who wins his game
    early: bool = False  # the game is still too far away to pick


@dataclass(frozen=True)
class Rating:
    score: int
    grade: str
    chance: float  # the sportsbooks' and ours together, or only ours if nobody else prices it
    value: float  # average profit per dollar if only our own chance is right
    realistic: float | None  # average profit per dollar at `chance`. None if it is only ours
    stake: float  # share of the bankroll
    parts: dict[str, float]
    broken: list[str]  # rules this bet breaks; empty for a recommended pick
    worth_from: float | None  # the lowest price that returns enough, whatever other rules say

    @property
    def recommended(self) -> bool:
        return not self.broken

    @property
    def tracked(self) -> bool:
        """Logged for the record. Bets not picked for lack of proof are too, to get that proof."""
        return set(self.broken) <= {HELD_BACK, *NOT_YET.values()}

    @property
    def held_back_by(self) -> str | None:
        """The rule on trial that is the only reason this bet is not a pick."""
        rules = {
            next((name for words, name in RULES_ON_TRIAL.items() if words in problem), None)
            for problem in self.broken
        }
        # Nearly every bet loses money. Only those that come close say something about the limit.
        if len(rules) != 1 or (self.realistic or 0) < 0:
            return None
        return rules.pop()


def _ramp(value: float, zero: float, full: float) -> float:
    return min(1.0, max(0.0, (value - zero) / (full - zero)))


def value_of(chance: float, push: float, price: float) -> float:
    return chance * price + push - 1


def joint_chance(judgment: Judgment, offer: Offer) -> float | None:
    """The average of the other sportsbooks, moved a little towards ours."""
    if offer.others_chance is None:
        return None
    ours = judgment.chance / (1 - judgment.push)
    a, b = (float(logit(min(0.999, max(0.001, each)))) for each in (offer.others_chance, ours))
    return float(expit(a + OUR_SAY * (b - a))) * (1 - judgment.push)


def _score(realistic: float | None, chance: float) -> tuple[int, str, dict[str, float]]:
    """Mostly the return, because only that has told good bets from bad ones on past prices."""
    parts = {
        "Return": 70 * _ramp(-1.0 if realistic is None else realistic, -0.02, BEST_RETURN),
        "Chance of winning": 30 * _ramp(chance, 0.35, 0.70),
    }
    score = round(sum(parts.values()))
    return score, next((grade for least, grade in GRADES if score >= least), "D"), parts


def _problems(market: Market, judgment: Judgment, offer: Offer) -> list[str]:
    """What is wrong with this bet itself comes first, what we have not tested yet last."""
    broken = []
    if offer.others_chance is not None:
        if offer.age_minutes is not None and offer.price * offer.others_chance > MAX_PAYBACK:
            broken.append(
                "the price looks like a mistake. It pays far more than the other sportsbooks think "
                "is fair, and a sportsbook may cancel a bet at a wrong price"
            )
        if offer.others < MIN_OTHERS:
            broken.append(
                "only one other source confirms it. One price can be old or wrong, so we want at "
                f"least {MIN_OTHERS}"
            )
        if abs(judgment.chance / (1 - judgment.push) - offer.others_chance) > MAX_MARKET_GAP:
            broken.append(
                "we disagree with the others. Our forecast is more than "
                f"{100 * MAX_MARKET_GAP:.0f} points away from theirs, and that usually means that "
                "somebody missed news"
            )
        if offer.game_gap > MAX_GAME_GAP:
            broken.append(
                "the sportsbooks expect a very different game. A key player may be out, so "
                "wait for the lineups"
            )
    else:
        broken.append(ONE_SIDED)
    broken += judgment.problems
    if offer.age_minutes is not None and offer.age_minutes > MAX_AGE_MINUTES:
        broken.append(f"the price is old. We saw it {offer.age_minutes:.0f} minutes ago")
    if offer.early:
        broken.append(EARLY)
    if market not in PLAYER_MARKETS:
        broken.append(HELD_BACK)
    elif market not in PROVEN:
        broken.append(NOT_YET[market])
    return broken


def rate(market: Market, judgment: Judgment, offer: Offer) -> Rating:
    joint, push = joint_chance(judgment, offer), judgment.push
    chance = judgment.chance if joint is None else joint
    realistic = None if joint is None else value_of(joint, push, offer.price)
    broken = _problems(market, judgment, offer)
    if joint is not None and chance > MAX_CHANCE and (realistic or 0) >= 0:
        broken.insert(
            0,
            f"it looks too good for such a likely bet. The estimate is {chance:.0%}, but on past "
            "prices bets like this won clearly less often than promised",
        )
    elif joint is not None and chance > MAX_CHANCE:
        broken.append(f"it is more likely than we pick. We stop at {MAX_CHANCE:.0%}")
    if realistic is not None and realistic < 0:
        broken.insert(
            0,
            f"the price is too low. On average it loses {abs(realistic):.1%} of what you bet",
        )
    elif realistic is not None and realistic < MIN_RETURN:
        broken.insert(0, TOO_SMALL)
    if chance < MIN_CHANCE:
        broken.insert(
            0,
            f"it loses too often. It wins {chance:.1%} of the time, "
            f"and we ask for {MIN_CHANCE:.0%}",
        )
    score, grade, parts = _score(realistic, chance)
    stake = 0.0 if broken else kelly_stake(chance / (1 - push), offer.price)
    return Rating(
        score, grade, chance, value_of(judgment.chance, push, offer.price), realistic, stake,
        parts, broken, None if joint is None else (1 - push + MIN_RETURN) / max(1e-6, joint),
    )  # fmt: skip


@dataclass(frozen=True)
class Leg:
    bet: Bet
    judgment: Judgment
    offer: Offer
    at_home: bool | None = None  # for a player: is it their team's home game?


def rate_parlay(legs: list[Leg], price: float | None = None) -> Rating:
    """`price` is what the app shows for the whole parlay.

    Without it, prices are multiplied. That only works for legs from different games, since
    sportsbooks set their own price for legs from the same one.
    """
    if len(legs) < 2:
        raise ValueError("a parlay needs at least two legs")
    if len({leg.offer.book for leg in legs}) > 1:
        raise ValueError("all legs must be at the same sportsbook")
    same_game = len({leg.bet.game_id for leg in legs}) < len(legs)
    if same_game and any(leg.judgment.push for leg in legs):
        raise ValueError("a same-game parlay needs lines that cannot tie, such as 20.5")
    if same_game and price is None:
        raise ValueError("type the price your app shows for the whole same-game parlay")
    payout = price or prod(leg.offer.price for leg in legs)
    bets = [leg.bet for leg in legs]
    homes = {leg.bet.player_id: bool(leg.at_home) for leg in legs if leg.bet.player_id}

    def value_at(singles: list[float]) -> float:
        if not any(leg.judgment.push for leg in legs):
            return chance_together(bets, singles, homes) * payout - 1
        # If one leg ties, the parlay is paid on the others, so a tie counts as winning at 1.0.
        shares = (
            single + leg.judgment.push / leg.offer.price
            for single, leg in zip(singles, legs, strict=True)
        )
        return payout * prod(shares) - 1

    ours = [leg.judgment.chance for leg in legs]
    known = [each for leg in legs if (each := joint_chance(leg.judgment, leg.offer)) is not None]
    joint = known if len(known) == len(legs) else None
    chance = chance_together(bets, joint or ours, homes)
    realistic = value_at(joint) if joint else None
    broken = [
        f"leg {number}: {problem}"
        for number, leg in enumerate(legs, start=1)
        for problem in _problems(leg.bet.market, leg.judgment, leg.offer)
    ]
    if len(legs) > MAX_LEGS:
        broken.append(f"it has too many legs. We stop at {MAX_LEGS}")
    if realistic is not None and realistic < MIN_PARLAY_RETURN:
        broken.append(
            f"the return is too small. It returns {realistic:+.1%} on average, and we ask for "
            f"+{MIN_PARLAY_RETURN:.0%}"
        )
    if chance < MIN_PARLAY_CHANCE:
        broken.append(
            f"it loses too often. It wins {chance:.1%} of the time, and we ask for "
            f"{MIN_PARLAY_CHANCE:.0%}"
        )
    score, grade, parts = _score(realistic, chance)
    stake = 0.0 if broken else kelly_stake(chance, payout)
    worth = None
    if realistic is not None:
        worth = payout * (1 + MIN_PARLAY_RETURN) / max(1e-6, realistic + 1)
    return Rating(score, grade, chance, value_at(ours), realistic, stake, parts, broken, worth)
