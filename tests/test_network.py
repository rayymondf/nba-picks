import numpy as np
import pytest

from nba_picks.model import network

ROWS = 6000


@pytest.fixture(scope="module")
def games():
    """Minutes follow the first factor. Points depend on two other factors together."""
    random = np.random.default_rng(2)
    x = random.normal(5, 2, size=(ROWS, 6))
    z = (x - 5) / 2
    extra = 3 * z[:, 0] + random.normal(0, 2, ROWS)
    start = random.uniform(5, 25, ROWS)
    effect = np.exp(0.2 * z[:, 1] * z[:, 2])
    return x, extra, start, effect, random.poisson(start * effect).astype(float)


def fit(games, monkeypatch, epochs=20):
    x, extra, start, _, points = games
    monkeypatch.setattr(network, "EPOCHS", epochs)
    return network.fit_network(x, extra, {"pts": (points, start)}, np.ones(ROWS))


def test_it_learns_minutes_and_how_two_factors_work_together(games, monkeypatch):
    x, extra, _, effect, _ = games
    minutes, factors = fit(games, monkeypatch).corrections(x)
    assert np.corrcoef(minutes, extra)[0, 1] > 0.75
    assert np.corrcoef(factors["pts"], effect)[0, 1] > 0.75
    assert factors["pts"].mean() == pytest.approx(effect.mean(), rel=0.05)


def test_the_same_games_give_the_same_network(games, monkeypatch):
    one, two = (fit(games, monkeypatch, 1).corrections(games[0][:50]) for _ in range(2))
    assert np.array_equal(one[0], two[0]) and np.array_equal(one[1]["pts"], two[1]["pts"])


def test_few_games_and_odd_values_do_not_break_it(games):
    x, extra, start, _, points = games
    few = network.fit_network(x[:40], extra[:40], {"pts": (points[:40], start[:40])}, np.ones(40))
    minutes, factors = few.corrections(x[:3] * 1e6)
    assert np.isfinite(minutes).all() and np.isfinite(factors["pts"]).all()
