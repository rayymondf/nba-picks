"""Test the model the way it will be used: train on the past, predict the next month.

There are no free records of old sportsbook lines, so player bets are tested on made-up
lines around each player's season average. That measures whether the chances are honest
and better than simple averages. It does not show that they beat a sportsbook.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import numpy.typing as npt
import polars as pl
from scipy.stats import norm

from nba_picks.model import games as game_model
from nba_picks.model import players
from nba_picks.model.chances import chance_over, fit_spread
from nba_picks.model.features import (
    ALL_STATS,
    COMBOS,
    DOUBLES,
    SMALL_STATS,
    STATS,
    Features,
    build,
    with_combos,
)
from nba_picks.model.games import TeamPoints
from nba_picks.model.history import Floats
from nba_picks.stats import matchups, tables
from nba_picks.workers import pool as worker_pool

type Bools = npt.NDArray[np.bool_]
STEPS = {
    "pts": 4, "reb": 2, "ast": 2, "fg3m": 1,
    "pts_reb": 5, "pts_ast": 5, "reb_ast": 3, "pts_reb_ast": 6,
    "stl": 1, "blk": 1, "tov": 1, "stl_blk": 1,
}  # fmt: skip
RATED = (
    pl.col("played")
    & (pl.col("x_games") >= 15)
    & (pl.col("x_minutes_recent") >= 15)
    & pl.col("complete")
)


@dataclass(frozen=True)
class Result:
    """Bets scored against what happened. Lower log loss is better."""

    bets: pl.DataFrame

    def summary(self) -> pl.DataFrame:
        def loss(column: str) -> pl.Expr:
            chance = pl.col(column).clip(0.001, 0.999)
            return -(pl.when(pl.col("won")).then(chance.log()).otherwise((1 - chance).log())).mean()

        return (
            self.bets.group_by("market", maintain_order=True)
            .agg(
                pl.len().alias("bets"),
                loss("model").alias("model"),
                loss("season_average").alias("season_average"),
                loss("last_ten").alias("last_ten"),
            )
            .with_columns(
                better_by=1 - pl.col("model") / pl.min_horizontal("season_average", "last_ten")
            )
        )

    def calibration(self) -> pl.DataFrame:
        """In each band of predicted chances, how often the bet won."""
        return (
            self.bets.with_columns(band=(pl.col("model") * 10).floor().clip(0, 9).cast(pl.Int32))
            .group_by("kind", "band")
            .agg(
                pl.len().alias("bets"),
                pl.col("model").mean().alias("predicted"),
                pl.col("won").mean().alias("happened"),
            )
            .with_columns(gap=pl.col("happened") - pl.col("predicted"))
            .sort("kind", "band")
        )


def months(rows: pl.DataFrame, season: int) -> list[tuple[date, date]]:
    """The season cut into calendar months."""
    days = rows.filter(pl.col("season") == season)["game_date"]
    starts = sorted(set(days.dt.month_start().to_list()))
    ends = [*starts[1:], date(starts[-1].year + 1, 1, 1)]
    return list(zip(starts, ends, strict=True))


def lines(rows: pl.DataFrame) -> Iterator[tuple[str, Floats, Bools]]:
    """Made-up lines near each player's average: stat, line, and whether it is a real one."""
    for stat in STATS:
        for shift in (-1, 0, 1):
            line = np.floor(rows[f"b_{stat}_season"].to_numpy()) + 0.5 + shift * STEPS[stat]
            yield stat, line, line > 0


def player_bets(
    model: players.PlayerModel, train: pl.DataFrame, test: pl.DataFrame
) -> list[pl.DataFrame]:
    past = train.filter(RATED)
    ones = np.ones(len(past))
    expected = model.predict(test)
    frames = []
    for stat in STEPS:
        actual = test[stat].to_numpy()
        spreads = {
            name: fit_spread(
                past[stat].to_numpy().astype(float), past[f"b_{stat}_{name}"].to_numpy(), ones
            )
            for name in ("season", "ten")
        }  # fmt: skip
        season = test[f"b_{stat}_season"].to_numpy()
        ten = test[f"b_{stat}_ten"].to_numpy()
        for shift in (-1, 0, 1):
            line = np.floor(season) + 0.5 + shift * STEPS[stat]
            possible = line > 0
            frames.append(
                pl.DataFrame(
                    {
                        "kind": "player", "market": stat, "season": test["season"],
                        "game_id": test["game_id"], "player_id": test["player_id"], "line": line,
                        "expected": expected[stat],
                        "model": model.chance_over(stat, line, expected),
                        "season_average": chance_over(line, season, spreads["season"]),
                        "last_ten": chance_over(line, ten, spreads["ten"]),
                        "won": actual > line,
                    }
                ).filter(pl.Series(possible))
            )  # fmt: skip
    for stat in DOUBLES:
        frames.append(
            pl.DataFrame(
                {
                    "kind": "player", "market": stat, "season": test["season"],
                    "game_id": test["game_id"], "player_id": test["player_id"], "line": 0.5,
                    "expected": expected[stat], "model": expected[stat],
                    "season_average": test[f"b_{stat}_season"],
                    "last_ten": test[f"b_{stat}_ten"],
                    "won": test[stat] > 0,
                }
            )
        )  # fmt: skip
    return frames


def game_bets(train: pl.DataFrame, test: pl.DataFrame) -> list[pl.DataFrame]:
    """The baseline for games is each team's strength rating, without lineups or rest."""
    frames = []

    def fit(margin: list[str], total: list[str]) -> dict[str, game_model.Line | TeamPoints]:
        a = game_model.fit(train, "margin", margin, game_model.HALF_LIFE_DAYS)
        b = game_model.fit(train, "total", total, game_model.HALF_LIFE_DAYS)
        return {
            "margin": a, "total": b,
            "score": TeamPoints(a, b, True), "allowed": TeamPoints(a, b, False),
        }  # fmt: skip

    models = fit(game_model.MARGIN_FEATURES, game_model.TOTAL_FEATURES)
    simple = fit(["edge_net"], ["level_points"])
    for market, shifts in (
        ("margin", (-9, -4, 0, 4, 9)),
        ("total", (-12, 0, 12)),
        ("score", (-8, 0, 8)),  # the home team's points, then the away team's
        ("allowed", (-8, 0, 8)),
    ):
        model, rating = models[market], simple[market]
        flat = train[market].to_numpy().astype(float)
        for shift in shifts:
            center = 0 if market == "margin" else round(float(flat[-400:].mean()))
            line = np.full(len(test), center + shift + (0.0 if shift == 0 and not center else 0.5))
            frames.append(
                pl.DataFrame(
                    {
                        "kind": "game", "market": market, "season": test["season"],
                        "game_id": test["game_id"],
                        "player_id": pl.Series([None] * len(test), dtype=pl.Int64), "line": line,
                        "expected": model.predict(test),
                        "model": model.chance_above(line, test),
                        "season_average": rating.chance_above(line, test),
                        "last_ten": norm.sf((line - flat.mean()) / flat.std()),
                        "won": test[market].to_numpy() > line,
                    }
                )
            )  # fmt: skip
    return frames


def add_baselines(rows: pl.DataFrame) -> pl.DataFrame:
    """Each player's plain season average and last-ten average before the game."""
    before = pl.col("played").cast(pl.Float64)
    games = with_combos(rows).filter(pl.col("played")).sort("game_date")
    games = games.with_columns(before.alias("one"))
    columns, counted = [], (*STATS, *SMALL_STATS, *DOUBLES)
    for stat in counted:
        value = pl.col(stat).cast(pl.Float64)
        columns += [
            (value.cum_sum() - value).over("player_id", "season").alias(f"sum_{stat}"),
            value.shift(1).rolling_mean(10, min_samples=1).over("player_id").alias(f"b_{stat}_ten"),
        ]
    games = games.with_columns(
        *columns, n=pl.int_range(pl.len()).over("player_id", "season")
    ).with_columns(
        *[
            (pl.col(f"sum_{stat}") / pl.col("n")).clip(0.05).alias(f"b_{stat}_season")
            for stat in (*STATS, *SMALL_STATS)
        ],
        # A few games say little about how often something rare happens.
        *[
            ((pl.col(f"sum_{stat}") + 6 * pl.col(stat).mean()) / (pl.col("n") + 6)).alias(
                f"b_{stat}_season"
            )
            for stat in DOUBLES
        ],
        *[pl.col(f"b_{stat}_ten").clip(0.05) for stat in (*STATS, *SMALL_STATS)],
    )  # fmt: skip
    averages = ("season", "ten")
    games = games.with_columns(
        [
            pl.sum_horizontal([f"b_{part}_{name}" for part in parts]).alias(f"b_{combo}_{name}")
            for combo, parts in COMBOS.items()
            for name in averages
        ]
    )
    keep = [f"b_{stat}_{name}" for stat in ALL_STATS for name in averages]
    return games.select("game_id", "player_id", *keep)


def test_seasons(data_dir: Path, first: int, seasons: list[int]) -> Result:
    known = list(range(first, max(seasons) + 1))
    box = tables.load_box(data_dir, known)
    shots, schedule = (tables.load(data_dir, name, known) for name in ("shots", "schedule"))
    return walk_forward(build(box, shots, schedule, matchups.load(data_dir, known)), seasons)


def _month(
    train: pl.DataFrame, test: pl.DataFrame, games: pl.DataFrame, tests: pl.DataFrame
) -> list[pl.DataFrame]:
    model = players.train(train)
    # In October no player has enough games to be rated yet, though teams may.
    frames = player_bets(model, train, test) if len(test) else []
    return frames + (game_bets(games, tests) if len(tests) else [])


def walk_forward(features: Features, seasons: list[int], workers: int = 4) -> Result:
    """Predict each month of `seasons` with a model trained only on earlier days."""
    rows = (
        with_combos(features.players)
        .join(add_baselines(features.players), on=["game_id", "player_id"], how="left")
        .filter(pl.col("played"))
    )
    games = game_model.build(features).filter(pl.col("t_game_number") >= 5)
    frames: list[pl.DataFrame] = []
    with worker_pool(workers) as pool:
        waiting = []
        for season in seasons:
            for start, end in months(rows, season):
                past, month = pl.col("game_date") < start, pl.col("game_date").is_between(
                    start, end, closed="left"
                )  # fmt: skip
                test, tests = rows.filter(month & RATED), games.filter(month)
                if len(test) or len(tests):
                    waiting.append(
                        pool.submit(_month, rows.filter(past), test, games.filter(past), tests)
                    )
        for job in waiting:
            frames += job.result()
    return Result(pl.concat(frames))
