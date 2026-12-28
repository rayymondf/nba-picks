import pytest

from nba_picks.odds.pricing import (
    american_to_decimal,
    decimal_to_american,
    expected_value,
    fair_chances,
    kelly_stake,
    margin,
    parlay,
    read_price,
)


@pytest.mark.parametrize(
    ("american", "decimal"), [(-110, 1.9091), (100, 2.0), (-100, 2.0), (400, 5.0), (-300, 1.3333)]
)
def test_american_to_decimal(american, decimal):
    assert american_to_decimal(american) == pytest.approx(decimal, abs=1e-4)


@pytest.mark.parametrize("american", [-10000, -300, -110, 100, 145, 2500])
def test_round_trip(american):
    assert decimal_to_american(american_to_decimal(american)) == american


@pytest.mark.parametrize("american", [0, 50, -99])
def test_impossible_prices_are_rejected(american):
    with pytest.raises(ValueError):
        american_to_decimal(american)


def test_even_prices_are_a_coin_flip():
    assert margin([1.9091, 1.9091]) == pytest.approx(0.0476, abs=1e-4)
    assert fair_chances([1.9091, 1.9091]) == pytest.approx([0.5, 0.5])


def test_margin_comes_mostly_off_the_long_shot():
    favourite, long_shot = fair_chances([american_to_decimal(-500), american_to_decimal(350)])
    assert favourite + long_shot == pytest.approx(1)
    proportional = (1 / 4.5) / (1 / 4.5 + 5 / 6)
    assert long_shot < proportional


def test_fair_chances_need_every_outcome():
    with pytest.raises(ValueError):
        fair_chances([1.9])


def test_examples_from_the_plan():
    assert expected_value(0.76, american_to_decimal(-300)) == pytest.approx(0.0133, abs=1e-4)
    assert expected_value(0.535, 2.0) == pytest.approx(0.07)
    assert expected_value(0.22, 5.0) == pytest.approx(0.10)


def test_stakes():
    assert kelly_stake(0.50, 1.91) == 0
    assert kelly_stake(0.535, 2.0) == 0.01  # a quarter of 7% is 1.75%, over the cap
    assert kelly_stake(0.51, 2.0) == pytest.approx(0.005)


def test_parlay_loses_margin_on_every_leg():
    chance, price = parlay([0.5] * 3, [1.9091] * 3)
    assert expected_value(chance, price) == pytest.approx(-0.13, abs=0.001)


@pytest.mark.parametrize(
    ("text", "price"),
    [("1.91", 1.91), ("1,91", 1.91), ("-110", 1.909), ("+250", 3.5), ("even", 2.0), ("150", 2.5),
     ("120.50", 120.5), ("7", 7.0), ("+1,250", 13.5)],
)  # fmt: skip
def test_typed_prices(text, price):
    assert read_price(text) == pytest.approx(price, abs=1e-3)


@pytest.mark.parametrize("text", ["abc", "0", "1", "-5", "50000.0", "1e99", "nan", "inf", "-inf"])
def test_nonsense_is_not_a_price(text):
    with pytest.raises(ValueError, match="is not a price"):
        read_price(text)
