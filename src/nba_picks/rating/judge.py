"""Step 1: how likely is this bet to win? Nothing in this file knows any sportsbook price."""

from dataclasses import dataclass, field

import numpy as np
import polars as pl

from nba_picks.model import games as game_model
from nba_picks.model.features import STATS
from nba_picks.model.history import Floats
from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import Market, Side

STAT_OF = {
    Market.POINTS: "pts",
    Market.REBOUNDS: "reb",
    Market.ASSISTS: "ast",
    Market.THREES: "fg3m",
}
# One in ten estimates falls more than this many standard errors below the middle.
CAUTION = 1.28
MIN_GAMES = 15
MIN_MINUTES = 15.0


@dataclass(frozen=True)
class Bet:
    game_id: int
    market: Market
    side: Side
    line: float | None = None  # as the sportsbook shows it for this side; None for moneylines
    player_id: int | None = None


@dataclass(frozen=True)
class Factor:
    name: str
    effect: float  # change in the chance compared with a typical game; positive helps the bet


@dataclass(frozen=True)
class Judgment:
    chance: float  # of winning
    push: float  # chance of a tie, when the stake is returned
    cautious: float  # the chance if the model is wrong in the direction that hurts
    expected: float  # the model's forecast of the number the bet is about
    factors: list[Factor]
    problems: list[str] = field(default_factory=list)  # reasons not to rely on it


def judge(forecast: Forecast, bet: Bet) -> Judgment:
    if bet.market in STAT_OF:
        return _judge_player(forecast, bet)
    return _judge_game(forecast, bet)


def _source_problems(forecast: Forecast) -> list[str]:
    problems = [] if forecast.news.known else ["no fresh injury report"]
    if forecast.days_behind:
        problems.append("last night's games are not in the stats yet")
    return problems


def _finish(
    forecast: Forecast, bet: Bet, above: Floats, tie: Floats, names: list[str], expected: float,
    problems: list[str],
) -> Judgment:  # fmt: skip
    """Arrays hold the main model first, then its half-sample copies, then the factor swaps."""
    wins = above if bet.side in (Side.OVER, Side.HOME) else 1 - above - tie
    copies = wins[1 : 1 + len(forecast.models.halves)]
    # A model trained on a random half of the games strays from the full one about as much
    # as the full one strays from the truth, as far as limited data is to blame.
    doubt = float(np.sqrt(np.mean((copies - wins[0]) ** 2)))
    effects = wins[0] - wins[1 + len(copies) :]
    factors = [Factor(name, float(effect)) for name, effect in zip(names, effects, strict=True)]
    return Judgment(
        chance=float(wins[0]),
        push=float(tie[0]),
        cautious=max(0.0, float(wins[0]) - CAUTION * doubt),
        expected=expected,
        factors=sorted(factors, key=lambda factor: -abs(factor.effect)),
        problems=problems,
    )


def _judge_player(forecast: Forecast, bet: Bet) -> Judgment:
    if bet.line is None:
        raise ValueError("a player bet needs a line")
    stat = STAT_OF[bet.market]
    rows = forecast.players.with_row_index("row").filter(
        (pl.col("player_id") == bet.player_id) & (pl.col("game_id") == bet.game_id)
    )
    if rows.is_empty():
        raise ValueError("this player is ruled out or not on a roster in this game")
    row = rows.row(0, named=True)
    at = slice(row["row"], row["row"] + 1)

    def one(expected: dict[str, Floats]) -> dict[str, Floats]:
        return {name: values[at] for name, values in expected.items()}

    model = forecast.models.players
    cases = [(model, forecast.expected)]
    cases += [
        (half.players, expected)
        for half, expected in zip(forecast.models.halves, forecast.half_expected, strict=True)
    ]
    cases += [(model, expected) for expected in forecast.without.values()]

    def above(line: float) -> Floats:
        return np.array(
            [m.chance_over(stat, np.array([line]), one(expected))[0] for m, expected in cases]
        )

    over = above(bet.line)
    tie = above(bet.line - 0.5) - over if float(bet.line).is_integer() else np.zeros_like(over)
    problems = _source_problems(forecast)
    if row["plain"] in forecast.news.uncertain:
        problems.append("listed as questionable")
    if row["x_games"] < MIN_GAMES:
        problems.append(f"only {row['x_games']:.0f} games this season")
    if row["expected_minutes"] < MIN_MINUTES:
        problems.append(f"only {row['expected_minutes']:.0f} minutes expected")
    return _finish(
        forecast, bet, over, tie, list(forecast.without), float(row[f"expected_{stat}"]), problems
    )


GAME_FACTORS = {
    "Team strength": ["net", "points", "power"],
    "Pace": ["pace"],
    "Available players": ["talent", "plus_minus"],
    "Lineup changes": ["talent_change"],
    "Rest and travel": ["rest", "busy", "travel", "altitude"],
    "League scoring lately": ["league_points"],
}


def _judge_game(forecast: Forecast, bet: Bet) -> Judgment:
    rows = forecast.games.filter(pl.col("game_id") == bet.game_id)
    if rows.is_empty():
        raise ValueError("this game is not on today's schedule")
    total = bet.market is Market.TOTAL
    if bet.market is Market.MONEYLINE:
        line = 0.0
    elif bet.line is None:
        raise ValueError("a spread or total needs a line")
    elif total:
        line = bet.line
    else:
        # Home -5.5 wins if the home margin is above 5.5; away +5.5 loses then.
        line = -bet.line if bet.side is Side.HOME else bet.line
    main = forecast.models.total if total else forecast.models.margin
    halves = [half.total if total else half.margin for half in forecast.models.halves]
    groups = {}
    for name, parts in GAME_FACTORS.items():
        swapped = [
            feature
            for feature in main.features
            if feature.removeprefix("edge_").removeprefix("level_") in parts
        ]
        if swapped:
            groups[name] = main.typical(rows, swapped)
    cases: list[tuple[game_model.Line, pl.DataFrame]] = [(main, rows)]
    cases += [(half, rows) for half in halves]
    cases += [(main, changed) for changed in groups.values()]

    def above(value: float) -> Floats:
        return np.array([m.chance_above(np.array([value]), row)[0] for m, row in cases])

    if bet.market is not Market.MONEYLINE and float(line).is_integer():
        over = above(line + 0.5)
        tie = above(line - 0.5) - over
    else:
        over = above(line)
        tie = np.zeros_like(over)
    expected = float(main.predict(rows)[0])
    return _finish(forecast, bet, over, tie, list(groups), expected, _source_problems(forecast))


def stat_name(market: Market) -> str:
    names = dict(zip(STATS, ("points", "rebounds", "assists", "threes"), strict=True))
    return names[STAT_OF[market]]
