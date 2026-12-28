"""Odds arithmetic. Prices are decimal odds unless a name says American."""

import re
from collections.abc import Sequence
from math import prod


def american_to_decimal(american: float) -> float:
    if -100 < american < 100:
        raise ValueError(f"not a valid American price: {american}")
    return 1 + (american / 100 if american > 0 else 100 / -american)


def decimal_to_american(price: float) -> int:
    if price <= 1:
        raise ValueError(f"not a valid decimal price: {price}")
    return round((price - 1) * 100) if price >= 2 else round(-100 / (price - 1))


HIGHEST = 10_000  # the best price any parlay could pay


def read_price(text: str) -> float:
    """Accepts American (-110, +120, even) or decimal (1.91) prices, as the apps offer both."""
    text = text.strip().lower()
    if re.fullmatch(r"[+-]\d{1,3}(,\d{3})+", text):
        text = text.replace(",", "")  # +1,250 is American, and not 1.25
    text = text.replace(",", ".")
    if text in ("even", "ev", "evs"):
        return 2.0
    try:
        value = float(text)
    except ValueError:
        value = 0.0
    # American prices are whole numbers from 100 up, so 120.5 is a decimal price.
    if 1 < value < 100 or ("." in text and 1 < value <= HIGHEST):
        return value
    if "." not in text and 100 <= abs(value) <= 100 * HIGHEST:
        return american_to_decimal(value)
    raise ValueError(f'"{text[:20]}" is not a price, type one such as 1.91 or -110')


def margin(prices: Sequence[float]) -> float:
    """How far the implied chances of all outcomes add up past 100%."""
    return sum(1 / price for price in prices) - 1


def fair_chances(prices: Sequence[float]) -> list[float]:
    """Remove a book's margin from the prices of every outcome of one bet.

    Uses the power method: each implied chance is raised to the same exponent so
    that they add up to 1. This takes more margin off long shots than off
    favourites, as books do when they set prices.
    """
    if len(prices) < 2 or any(price <= 1 for price in prices):
        raise ValueError("need a valid price for every outcome")
    implied = [1 / price for price in prices]
    low, high = 0.01, 100.0
    for _ in range(100):
        exponent = (low + high) / 2
        if sum(chance**exponent for chance in implied) > 1:
            low = exponent
        else:
            high = exponent
    chances = [chance**high for chance in implied]
    total = sum(chances)
    return [chance / total for chance in chances]


def expected_value(chance: float, price: float) -> float:
    """Average profit per dollar staked."""
    return chance * price - 1


def kelly_stake(chance: float, price: float, fraction: float = 0.25, cap: float = 0.01) -> float:
    """Share of the bankroll to stake. Zero when the bet has no edge."""
    edge = expected_value(chance, price)
    return min(cap, fraction * edge / (price - 1)) if edge > 0 else 0.0


def parlay(chances: Sequence[float], prices: Sequence[float]) -> tuple[float, float]:
    """Combined chance and price, valid only when the legs are independent."""
    if len(chances) != len(prices) or len(chances) < 2:
        raise ValueError("a parlay needs at least two legs, each with a chance and a price")
    return prod(chances), prod(prices)
