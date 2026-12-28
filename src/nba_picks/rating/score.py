"""Steps 2 and 3: what does the price pay, which rules hold, and how good is the bet?

The rules and weights are listed in docs/MODEL.md. They are starting values, locked until
paper trading gives evidence to change them.
"""

from dataclasses import dataclass
from math import prod

from scipy.special import expit, logit

from nba_picks.odds.models import POINT_TOTALS, Market
from nba_picks.odds.pricing import kelly_stake
from nba_picks.rating.judge import Bet, Judgment
from nba_picks.rating.together import chance_together

MIN_VALUE = 0.03
MIN_PARLAY_VALUE = 0.05
MIN_CHANCE = 0.40
MAX_AGE_MINUTES = 5.0
MIN_BOOKS = 2
MAX_MARKET_GAP = 0.12
# With everyone known, our chance to win a game was further from the sportsbooks' in only 1.6% of
# 2,867 games. So a bigger gap means that somebody is out and we have not heard it yet.
MAX_GAME_GAP = 0.20
# A price that would pay this much on average, if the other books are right, is almost always a
# mistake in the feed or at the book. FanDuel once showed 76.0 for a bet others had at 1.2.
MAX_PAYBACK = 1.25
# How much of our disagreement with the sportsbooks has turned out to be right. Measured on
# 6,881 real lines, see docs/EXPERIMENTS.md. `tracking/trust.py` keeps learning it.
TRUST = 0.39
FACTOR = 0.01
MAJOR = 0.03
MAX_LEGS = 3
GRADES = ((70, "A"), (55, "B"), (40, "C"))
# Game lines: past closing spreads beat the model, and its totals came out too high in the
# final test, see docs/EXPERIMENTS.md. They are rated but not recommended for now.
HELD_BACK = "our model has not shown it can beat sportsbooks on game lines"
ONE_SIDED = "no sportsbook prices both sides of it, so its price cannot be checked"
# Past picks with less than this did not beat the last price before tip-off. Those with more did.
MIN_REALISTIC = 0.02
TOO_SMALL = (
    f"its realistic return is under +{MIN_REALISTIC:.0%}, and an edge that small is not proven"
)
# Words that tell which rule a problem comes from. A bet that only one of these rules holds back
# is followed too, so its results show whether the rule is worth keeping.
RULES_ON_TRIAL = {
    "fewer than two basketball reasons": "Two reasons for it",
    "is strongly against it": "Nothing strongly against it",
    "no second sportsbook": "A second sportsbook",
    "from the sportsbooks' average": "Within 12 points",
    "expect a very different game": "Same view of the game",
    "if our chance is a little too high": "Careful return",
    TOO_SMALL: "Realistic return",
    "it wins only": "40% chance",
    "minutes expected": "15 minutes",
    "games this season": "15 games",
    "after a long absence": "Not his first game back",
    "listed as questionable": "Not questionable",
}
UNPROVEN = {Market.SPREAD, Market.MONEYLINE, *POINT_TOTALS}


@dataclass(frozen=True)
class Offer:
    """A price at one sportsbook, and what other books say about the same bet."""

    book: str
    price: float  # decimal
    age_minutes: float | None = None  # None if the person typed the price in
    books: int = 1  # how many books quote this exact bet
    best_price: float | None = None  # the best of those prices
    market_chance: float | None = None  # the books' average chance without their margin
    trust: float = TRUST  # the share of our disagreement with them that proves right
    game_gap: float = 0.0  # for a player's bet: how far apart we are on who wins his game


@dataclass(frozen=True)
class Rating:
    score: int
    grade: str
    value: float  # average profit per dollar
    cautious_value: float
    # What such bets have really returned: our edge, cut to the share that proved right. It
    # needs the books' prices, so it is only used to hold bets back and to size stakes.
    realistic: float | None
    stake: float  # share of the bankroll
    parts: dict[str, float]
    broken: list[str]  # rules this bet breaks; empty for a recommended pick
    worth_from: float  # the lowest price at which it pays enough, whatever the other rules say

    @property
    def recommended(self) -> bool:
        return not self.broken and self.grade != "D"

    @property
    def tracked(self) -> bool:
        """Logged for the record. Game lines are too, so the record can prove them or not."""
        return self.grade != "D" and set(self.broken) <= {HELD_BACK}

    @property
    def held_back_by(self) -> str | None:
        """The rule on trial that is the only reason this bet is not a pick."""
        if self.grade == "D":
            return None
        rules = {
            next((name for words, name in RULES_ON_TRIAL.items() if words in problem), None)
            for problem in self.broken
        }
        return rules.pop() if len(rules) == 1 else None


def _worth_from(price: float, tie: float, least: float, values: list[float | None]) -> float:
    """The price at which our return, the careful one and the realistic one are all high enough.

    A return is chance x price + tie - 1, so each chance follows from the return at `price`.
    """
    needs = [least, 0.0, MIN_REALISTIC]
    known = [(need, value) for need, value in zip(needs, values, strict=True) if value is not None]
    return max(price * (1 - tie + need) / max(1e-6, value + 1 - tie) for need, value in known)


def _ramp(value: float, zero: float, full: float) -> float:
    return min(1.0, max(0.0, (value - zero) / (full - zero)))


def value_of(chance: float, push: float, price: float) -> float:
    return chance * price + push - 1


def realistic_chance(judgment: Judgment, offer: Offer) -> float | None:
    """Between the sportsbooks' chance and ours, as far towards ours as the past supports."""
    if offer.market_chance is None:
        return None
    ours = judgment.chance / (1 - judgment.push)
    a, b = (float(logit(min(0.999, max(0.001, each)))) for each in (offer.market_chance, ours))
    return float(expit(a + offer.trust * (b - a))) * (1 - judgment.push)


def _parts(
    value: float, chance: float, support: float, doubt: float, payout_gap: float
) -> dict[str, float]:
    return {
        "Reward": 35 * _ramp(value, 0.0, 0.15),
        "Risk": 25 * _ramp(chance, 0.35, 0.70),
        "Basketball factors": 15 * support,
        "Confidence": 15 * (1 - _ramp(doubt, 0.0, 0.10)),
        "Payout against other books": 10 * (1 - _ramp(payout_gap, 0.0, 0.02)),
    }


def _support(judgment: Judgment) -> float:
    """1 when every factor that matters helps the bet, 0 when they cancel out or oppose it."""
    effects = [f.effect for f in judgment.factors if abs(f.effect) >= FACTOR]
    size = sum(map(abs, effects))
    return max(0.0, sum(effects) / size) if size else 0.0


def _payout_gap(offer: Offer) -> float:
    return 1 - offer.price / offer.best_price if offer.best_price else 0.0


def _grade(parts: dict[str, float]) -> tuple[int, str]:
    score = round(sum(parts.values()))
    return score, next((grade for least, grade in GRADES if score >= least), "D")


def _leg_problems(market: Market, judgment: Judgment, offer: Offer) -> list[str]:
    broken = list(judgment.problems)
    if market in UNPROVEN:
        broken.append(HELD_BACK)
    helping = [f for f in judgment.factors if f.effect >= FACTOR]
    against = [f for f in judgment.factors if f.effect <= -MAJOR]
    if len(helping) < 2:
        broken.append("fewer than two basketball reasons support it")
    broken += [f"{factor.name.lower()} is strongly against it" for factor in against]
    if offer.age_minutes is not None and offer.age_minutes > MAX_AGE_MINUTES:
        broken.append(f"the price is {offer.age_minutes:.0f} minutes old")
    if offer.books < MIN_BOOKS:
        broken.append("no second sportsbook has this exact bet")
    # Comparing with the market only holds a bet back. It never changes the chance.
    if offer.market_chance is None:
        broken.append(ONE_SIDED)
    else:
        ours = judgment.chance / (1 - judgment.push)
        if abs(ours - offer.market_chance) > MAX_MARKET_GAP:
            broken.append(
                "more than 12 points from the sportsbooks' average, so we may be missing news"
            )
        if offer.game_gap > MAX_GAME_GAP:
            broken.append(
                "the sportsbooks expect a very different game, so a key player may be out: "
                "wait for the lineups"
            )
        if offer.age_minutes is not None and offer.price * offer.market_chance > MAX_PAYBACK:
            broken.append(
                "it pays far more than at every other sportsbook, so it looks like a mistake"
            )
    return broken


def rate(market: Market, judgment: Judgment, offer: Offer) -> Rating:
    value = value_of(judgment.chance, judgment.push, offer.price)
    cautious = value_of(judgment.cautious, judgment.push, offer.price)
    parts = _parts(
        value, judgment.chance, _support(judgment), judgment.chance - judgment.cautious,
        _payout_gap(offer),
    )  # fmt: skip
    broken = _leg_problems(market, judgment, offer)
    if value < MIN_VALUE:
        broken.append(f"expected return is {value:+.1%}, below +{MIN_VALUE:.0%}")
    elif cautious < 0:
        broken.append("it loses money if our chance is a little too high")
    likely = realistic_chance(judgment, offer)
    realistic = None if likely is None else value_of(likely, judgment.push, offer.price)
    if realistic is not None and realistic < MIN_REALISTIC:
        broken.append(TOO_SMALL)
    if judgment.chance < MIN_CHANCE:
        broken.append(f"it wins only {judgment.chance:.0%} of the time, below {MIN_CHANCE:.0%}")
    score, grade = _grade(parts)
    stake = 0.0 if broken or not likely else kelly_stake(likely / (1 - judgment.push), offer.price)
    worth = _worth_from(offer.price, judgment.push, MIN_VALUE, [value, cautious, realistic])
    return Rating(score, grade, value, cautious, realistic, stake, parts, broken, worth)


@dataclass(frozen=True)
class Leg:
    bet: Bet
    judgment: Judgment
    offer: Offer
    at_home: bool | None = None  # for a player: is it their team's home game?


def parlay_chance(legs: list[Leg], cautious: bool = False) -> float:
    """The chance that every leg wins, allowing for how legs in one game move together."""
    homes = {leg.bet.player_id: bool(leg.at_home) for leg in legs if leg.bet.player_id}
    chances = [leg.judgment.cautious if cautious else leg.judgment.chance for leg in legs]
    return chance_together([leg.bet for leg in legs], chances, homes)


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
    chance, cautious = parlay_chance(legs), parlay_chance(legs, cautious=True)
    if same_game and any(leg.judgment.push for leg in legs):
        raise ValueError("a same-game parlay needs lines that cannot tie, such as 20.5")
    if same_game and price is None:
        raise ValueError("type the price your app shows for the whole same-game parlay")
    payout = price or prod(leg.offer.price for leg in legs)
    # If one leg ties, the parlay is paid on the others, so a tie counts as winning at 1.0.
    ties = [(leg.judgment.push, leg.offer.price) for leg in legs]

    def value_at(win: float, singles: list[float]) -> float:
        if not any(push for push, _ in ties):
            return win * payout - 1
        shares = zip(singles, ties, strict=True)
        return payout * prod(single + push / paid for single, (push, paid) in shares) - 1

    value = value_at(chance, [leg.judgment.chance for leg in legs])
    cautious_value = value_at(cautious, [leg.judgment.cautious for leg in legs])
    support = sum(_support(leg.judgment) for leg in legs) / len(legs)
    # Nobody else quotes the same same-game parlay, so it earns no points for its payout.
    best = prod(leg.offer.best_price or leg.offer.price for leg in legs)
    gap = 1.0 if same_game else 1 - payout / best
    parts = _parts(value, chance, support, chance - cautious, gap)
    broken = [
        f"leg {number}: {problem}"
        for number, leg in enumerate(legs, start=1)
        for problem in _leg_problems(leg.bet.market, leg.judgment, leg.offer)
    ]
    if len(legs) > MAX_LEGS:
        broken.append(f"more than {MAX_LEGS} legs")
    if value < MIN_PARLAY_VALUE:
        broken.append(f"expected return is {value:+.1%}, below +{MIN_PARLAY_VALUE:.0%}")
    elif cautious_value < 0:
        broken.append("it loses money if our chance is a little too high")
    known = [each for leg in legs if (each := realistic_chance(leg.judgment, leg.offer))]
    likely = None
    if len(known) == len(legs):
        homes = {leg.bet.player_id: bool(leg.at_home) for leg in legs if leg.bet.player_id}
        likely = chance_together([leg.bet for leg in legs], known, homes)
    realistic = None if likely is None else value_at(likely, known)
    if realistic is not None and realistic < MIN_REALISTIC:
        broken.append(TOO_SMALL)
    if chance < MIN_CHANCE:
        broken.append(f"it wins only {chance:.0%} of the time, below {MIN_CHANCE:.0%}")
    score, grade = _grade(parts)
    stake = 0.0 if broken or likely is None else kelly_stake(likely, payout)
    worth = _worth_from(payout, 0.0, MIN_PARLAY_VALUE, [value, cautious_value, realistic])
    return Rating(score, grade, value, cautious_value, realistic, stake, parts, broken, worth)
