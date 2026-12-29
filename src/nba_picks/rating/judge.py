"""Step 1: how likely is this bet to win? Nothing in this file knows any sportsbook price."""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from math import floor

import numpy as np
import polars as pl

from nba_picks.model import games as game_model
from nba_picks.model.history import Floats
from nba_picks.model.tonight import Forecast, Models
from nba_picks.odds.models import POINT_TOTALS, YES_OR_NO, Market, Side

STAT_OF = {
    Market.POINTS: "pts",
    Market.REBOUNDS: "reb",
    Market.ASSISTS: "ast",
    Market.THREES: "fg3m",
    Market.POINTS_REBOUNDS: "pts_reb",
    Market.POINTS_ASSISTS: "pts_ast",
    Market.REBOUNDS_ASSISTS: "reb_ast",
    Market.POINTS_REBOUNDS_ASSISTS: "pts_reb_ast",
    Market.STEALS: "stl",
    Market.BLOCKS: "blk",
    Market.TURNOVERS: "tov",
    Market.STEALS_BLOCKS: "stl_blk",
    Market.DOUBLE_DOUBLE: "dd",
    Market.TRIPLE_DOUBLE: "td",
}
STAT_NAMES = {
    "pts": "points",
    "reb": "rebounds",
    "ast": "assists",
    "fg3m": "threes",
    "pts_reb": "points + rebounds",
    "pts_ast": "points + assists",
    "reb_ast": "rebounds + assists",
    "pts_reb_ast": "points + rebounds + assists",
    "stl": "steals",
    "blk": "blocks",
    "tov": "turnovers",
    "stl_blk": "steals + blocks",
    "dd": "double-double",
    "td": "triple-double",
}
# One in ten estimates falls more than this many standard errors below the middle.
CAUTION = 1.28
NO_REPORT = "there is no fresh injury report. Somebody may be out without us knowing it"
MIN_GAMES = 15
MIN_MINUTES = 15.0
# In the first game back after this many days, players have played about a minute less than
# forecast, and overs were rated about 2 points too high. See docs/EXPERIMENTS.md.
LONG_ABSENCE = 17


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
    start: float | None = None  # chance to be in the starting five, until his team names it


def judge(forecast: Forecast, bet: Bet) -> Judgment:
    """The answer cannot change until the forecast does, so each bet is judged only once."""
    judgment: Judgment | None = forecast.judged.get(bet)
    if judgment is None:
        judgment = forecast.judged[bet] = _judge(forecast, bet)
    return judgment


def _judge(forecast: Forecast, bet: Bet) -> Judgment:
    if (bet.side in (Side.HOME, Side.AWAY)) != (bet.market in (Market.MONEYLINE, Market.SPREAD)):
        raise ValueError(f"{bet.side.value} is not a side of this bet")
    if bet.market in STAT_OF:
        return _judge_player(forecast, bet)
    if bet.player_id is not None:
        raise ValueError("a bet on a game has no player")
    return _judge_game(forecast, bet)


def _source_problems(forecast: Forecast) -> list[str]:
    problems = [] if forecast.news.known else [NO_REPORT]
    if forecast.days_behind:
        problems.append(
            "last night's games are not in the stats yet. "
            "Picks come back by themselves once they are"
        )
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


def prepare(forecast: Forecast, bets: Iterable[Bet]) -> None:
    """Work out the chances behind many player bets at once, which is far quicker."""
    wanted: dict[str, set[tuple[int, int]]] = {}
    for bet in bets:
        found = forecast.people.get((bet.game_id, bet.player_id or 0))
        if bet.market in STAT_OF and bet.line is not None and found:
            stat, row = STAT_OF[bet.market], found[0]
            for number in _numbers(bet.line):
                if (row, stat, number) not in forecast.known:
                    wanted.setdefault(stat, set()).add((row, number))
    model = forecast.models.players
    cases = [(model, forecast.expected)]
    cases += [
        (half.players, expected)
        for half, expected in zip(forecast.models.halves, forecast.half_expected, strict=True)
    ]
    cases += [(model, expected) for expected in forecast.without.values()]
    for stat, pairs in wanted.items():
        ordered = sorted(pairs)
        rows, numbers = (np.array(each) for each in zip(*ordered, strict=True))
        chances = np.array(
            [
                case.chance_over(
                    stat,
                    numbers + 0.5,
                    {"minutes": expected["minutes"][rows], stat: expected[stat][rows]},
                )
                for case, expected in cases
            ]
        )
        for at, (row, number) in enumerate(ordered):
            forecast.known[row, stat, number] = chances[:, at]


def _numbers(line: float) -> list[int]:
    """To win an over the result must be above the first. A second is needed for a tie."""
    return [int(line), int(line) - 1] if float(line).is_integer() else [floor(line)]


def _judge_player(forecast: Forecast, bet: Bet) -> Judgment:
    if bet.line is None:
        raise ValueError("a player bet needs a line")
    if bet.line < 0 or bet.line * 2 % 1:
        raise ValueError("a player's line is a whole or half number, such as 20.5")
    if bet.market in YES_OR_NO and bet.line != 0.5:
        raise ValueError("a double-double or triple-double happens or not, so it has no line")
    found = forecast.people.get((bet.game_id, bet.player_id or 0))
    if found is None:
        raise ValueError("that player is out or not expected to play")
    prepare(forecast, [bet])
    number, row = found
    stat = STAT_OF[bet.market]
    over, *reached = (forecast.known[number, stat, least] for least in _numbers(bet.line))
    tie = reached[0] - over if reached else np.zeros_like(over)
    problems = _source_problems(forecast)
    if row["plain"] in forecast.news.uncertain:
        problems.append("he is listed as questionable. He may not play, or less than usual")
    if row["x_days_off"] >= LONG_ABSENCE:
        problems.append("his first game back after a long absence. Players usually play less in it")
    # Counted with a weight that fades, so that 15 games can come out as 14.9999999.
    if round(row["x_games"], 3) < MIN_GAMES:
        problems.append(
            f"we know too little about him. He has {row['x_games']:.0f} games this season, and we "
            f"ask for {MIN_GAMES}"
        )
    if row["expected_minutes"] < MIN_MINUTES:
        problems.append(
            f"he plays too little. We expect {row['expected_minutes']:.1f} minutes, and our "
            "forecast is weakest for players with few minutes"
        )
    judgment = _finish(
        forecast, bet, over, tie, list(forecast.without), float(row[f"expected_{stat}"]), problems
    )
    return judgment if row["five_known"] else replace(judgment, start=row["start"])


GAME_FACTORS = {
    "Team strength": ["net", "points", "power"],
    "Pace": ["pace"],
    "Available players": ["talent", "plus_minus"],
    "Lineup changes": ["talent_change"],
    "Rest and travel": ["rest", "busy", "travel", "altitude"],
    "League scoring lately": ["league_points", "league_surprise"],
}


def _judge_game(forecast: Forecast, bet: Bet) -> Judgment:
    rows = forecast.games.filter(pl.col("game_id") == bet.game_id)
    if rows.is_empty():
        raise ValueError("this game is not on today's schedule")
    total = bet.market in POINT_TOTALS
    if bet.market is Market.MONEYLINE:
        line = 0.0
    elif bet.line is None:
        raise ValueError("a spread or total needs a line")
    elif total:
        line = bet.line
    else:
        # Home -5.5 wins if the home margin is above 5.5; away +5.5 loses then.
        line = -bet.line if bet.side is Side.HOME else bet.line

    def model_of(models: Models) -> game_model.Line | game_model.TeamPoints:
        if bet.market is Market.TOTAL:
            return models.total
        if total:
            home = bet.market is Market.HOME_TOTAL
            return game_model.TeamPoints(models.margin, models.total, home)
        return models.margin

    main = model_of(forecast.models)
    halves = [model_of(half) for half in forecast.models.halves]
    groups = {}
    for name, parts in GAME_FACTORS.items():
        swapped = [
            feature
            for feature in main.features
            if feature.removeprefix("edge_").removeprefix("level_") in parts
        ]
        if swapped:
            groups[name] = main.typical(rows, swapped)
    cases: list[tuple[game_model.Line | game_model.TeamPoints, pl.DataFrame]] = [(main, rows)]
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
    return STAT_NAMES[STAT_OF[market]]
