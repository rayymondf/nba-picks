"""Predict the margin and total points of a game."""

from dataclasses import dataclass

import numpy as np
import polars as pl
from scipy.stats import norm

from nba_picks.model.features import CARRY, TEAM_HALF_LIFE, Features
from nba_picks.model.history import Floats, past_sums, shrink
from nba_picks.model.players import recency_weights

EDGES = ["net", "talent", "talent_change", "rest", "busy", "travel", "altitude"]
LEVELS = ["points", "pace", "talent", "talent_change", "rest", "busy"]
RIDGE = 30.0


def lineup_talent(players: pl.DataFrame) -> pl.DataFrame:
    """Expected box-score production (Hollinger's game score) of tonight's players."""
    x = pl.col
    made = (x("x_pts_rate") - x("x_fg3m_rate") - x("x_fta_rate") * x("x_ft_pct")) / 2
    value = (
        x("x_pts_rate") + 0.4 * made - 0.7 * x("x_fga_rate")
        - 0.4 * x("x_fta_rate") * (1 - x("x_ft_pct"))
        + 0.4 * x("x_oreb_rate") + 0.3 * x("x_reb_rate") + x("x_stl_rate")
        + 0.7 * x("x_ast_rate") + 0.7 * x("x_blk_rate") - 0.4 * x("x_pf_rate") - x("x_tov_rate")
    )  # fmt: skip
    minutes = x("x_minutes_in_role") * x("x_play_rate")
    return (
        players.group_by("game_id", "team_id")
        .agg(talent=(value * minutes).sum() / minutes.sum() * 240)
        .sort("game_id", "team_id")
    )


def build(features: Features) -> pl.DataFrame:
    """One row per game: home side minus away side, and the two sides added up."""
    teams = features.games.join(lineup_talent(features.players), on=["game_id", "team_id"]).sort(
        "game_date", "game_id", "team_id"
    )
    team = teams["team_id"].cast(pl.Int64).to_numpy()
    day = teams["game_date"].cast(pl.Int64).to_numpy()
    season = teams["season"].cast(pl.Int64).to_numpy()
    talent = teams["talent"].to_numpy()
    past = past_sums(
        team, day, season, np.column_stack([np.ones_like(talent), talent]), TEAM_HALF_LIFE, CARRY
    )
    usual = shrink(past[:, 1], past[:, 0], talent, 2)
    teams = teams.with_columns(talent_change=pl.Series(talent - usual))
    keep = {
        "net": pl.col("t_offense") - pl.col("t_defense"),
        "points": pl.col("t_offense") + pl.col("t_defense"),
        "pace": pl.col("t_pace"),
        "talent": pl.col("talent"),
        "talent_change": pl.col("talent_change"),
        "rest": pl.col("t_rest").clip(0, 3).cast(pl.Float64),
        "busy": pl.col("t_busy").cast(pl.Float64),
        "travel": pl.col("t_travel") / 1000,
        "altitude": pl.col("t_altitude"),
    }
    side = teams.select(
        "game_id", "game_date", "season", "season_type", "team_id", "opponent_id", "is_home",
        "score", "allowed", "t_game_number", **keep,
    )  # fmt: skip
    home = side.filter(pl.col("is_home"))
    away = side.filter(pl.col("is_home").not_()).select(
        "game_id", *[pl.col(name).alias(f"away_{name}") for name in keep]
    )
    games = home.join(away, on="game_id")
    games = games.sort("game_date", "game_id")
    points = (games["score"] + games["allowed"]).to_numpy().astype(float)
    today = games["game_date"].cast(pl.Int64).to_numpy()
    everyone = np.zeros_like(today)
    lately = past_sums(
        everyone, today, everyone, np.column_stack([points, np.ones_like(points)]), 14.0, 1.0
    )
    return games.with_columns(
        *[(pl.col(c) - pl.col(f"away_{c}")).alias(f"edge_{c}") for c in EDGES],
        *[(pl.col(c) + pl.col(f"away_{c}")).alias(f"level_{c}") for c in LEVELS],
        # Scoring across the league drifts, sometimes quickly, as officiating changes.
        league_points=pl.Series(shrink(lately[:, 0], lately[:, 1], 225.0, 10)),
        level_playoffs=(pl.col("season_type") != 2).cast(pl.Float64),
        margin=pl.col("score") - pl.col("allowed"),
        total=pl.col("score") + pl.col("allowed"),
    )


@dataclass(frozen=True)
class Line:
    """A ridge regression with normally distributed misses."""

    features: list[str]
    center: Floats
    scale: Floats
    intercept: float
    slopes: Floats
    miss: float

    def predict(self, games: pl.DataFrame) -> Floats:
        x = (games.select(self.features).to_numpy() - self.center) / self.scale
        result: Floats = self.intercept + x @ self.slopes
        return result

    def chance_above(self, line: Floats, games: pl.DataFrame) -> Floats:
        """The chance of finishing above a half-point line."""
        result: Floats = norm.sf((line - self.predict(games)) / self.miss)
        return result


def fit(games: pl.DataFrame, target: str, features: list[str], half_life_days: float) -> Line:
    x = games.select(features).to_numpy()
    y = games[target].to_numpy().astype(float)
    weights = recency_weights(games, half_life_days)
    center = np.average(x, axis=0, weights=weights)
    scale = np.maximum(x.std(axis=0), 1e-6)
    z = (x - center) / scale
    intercept = float(np.average(y, weights=weights))
    slopes = np.linalg.solve(
        (z * weights[:, None]).T @ z + RIDGE * np.eye(z.shape[1]),
        (z * weights[:, None]).T @ (y - intercept),
    )
    residual = y - intercept - z @ slopes
    miss = float(np.sqrt(np.average(residual**2, weights=weights)))
    return Line(features, center, scale, intercept, slopes, miss)


MARGIN_FEATURES = [f"edge_{name}" for name in EDGES]
TOTAL_FEATURES = [f"level_{name}" for name in LEVELS] + ["level_playoffs", "league_points"]
