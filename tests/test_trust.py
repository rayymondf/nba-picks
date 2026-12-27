from datetime import UTC, datetime

import numpy as np
import pytest
from scipy.special import expit, logit

from nba_picks.odds.models import Market
from nba_picks.rating.score import TRUST
from nba_picks.storage.database import stamp, transaction
from nba_picks.tracking.trust import learn, shares

NOW = stamp(datetime(2026, 1, 15, tzinfo=UTC))


def add(connection, market, right, lines, seed=1, per_game=10):
    """Graded forecasts where `right` of our disagreement with the sportsbooks is right."""
    random = np.random.default_rng(seed)
    theirs = random.uniform(0.4, 0.6, lines)
    apart = random.normal(0, 0.4, lines)
    won = random.random(lines) < expit(logit(theirs) + right * apart)
    ours = expit(logit(theirs) + apart)
    with transaction(connection):
        connection.executemany(
            "INSERT INTO forecasts (day, game_id, player_id, market, player, version, made_at, "
            "commence_time, line, chance, market_chance, expected, actual, graded_at) "
            "VALUES ('2026-01-14', ?, ?, ?, '', '', ?, ?, 10.5, ?, ?, 10, ?, ?)",
            [
                [n // per_game, n, market.value, NOW, NOW, float(ours[n]), float(theirs[n]),
                 11.0 if won[n] else 9.0, NOW]
                for n in range(lines)
            ],
        )  # fmt: skip


def test_without_results_it_keeps_the_measured_share(connection):
    assert shares(connection) == {None: TRUST}


def test_a_few_results_hardly_move_it(connection):
    add(connection, Market.POINTS, right=1.0, lines=60)
    assert shares(connection)[None] == pytest.approx(TRUST, abs=0.05)


def test_many_results_decide_it_for_each_stat(connection):
    add(connection, Market.POINTS, right=0.9, lines=20_000)
    add(connection, Market.THREES, right=0.0, lines=20_000, seed=2)
    learned = learn(connection)
    assert learned[Market.POINTS].share == pytest.approx(0.9, abs=0.12)
    assert learned[Market.THREES].share == pytest.approx(0.0, abs=0.12)
    assert learned[Market.THREES].share < learned[None].share < learned[Market.POINTS].share
    assert learned[None].lines == 40_000 and learned[None].error < 0.05


def test_lines_that_win_together_prove_less(connection):
    add(connection, Market.POINTS, right=0.4, lines=2000)
    apart = learn(connection)[Market.POINTS]
    with transaction(connection):
        # Every line ten times over, in the same game: more lines, but no more proof.
        for copy in range(1, 10):
            connection.execute(
                "INSERT INTO forecasts SELECT day, game_id, player_id + ? * 10000, market, player, "
                "version, made_at, commence_time, line, chance, market_chance, expected, actual, "
                "graded_at FROM forecasts WHERE player_id < 10000",
                [copy],
            )
    together = learn(connection)[Market.POINTS]
    assert together.lines == 20_000
    assert together.error == pytest.approx(apart.error, rel=0.25)


def test_ties_players_who_sat_out_and_unpriced_lines_do_not_count(connection):
    add(connection, Market.POINTS, right=0.5, lines=3)
    with transaction(connection):
        connection.execute("UPDATE forecasts SET actual = 10.5 WHERE player_id = 0")
        connection.execute("UPDATE forecasts SET actual = NULL WHERE player_id = 1")
        connection.execute("UPDATE forecasts SET market_chance = NULL WHERE player_id = 2")
    assert shares(connection) == {None: TRUST}
