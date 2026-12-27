"""Predict the margin and total points of a game."""

from dataclasses import dataclass

import numpy as np
import polars as pl
from scipy.stats import norm

from nba_picks.model.features import CARRY, TEAM_HALF_LIFE, Features
from nba_picks.model.history import Floats, past_sums, shrink
from nba_picks.model.players import recency_weights
from nba_picks.model.recipe import Straight

EDGES = ["net", "talent", "talent_change", "plus_minus", "rest", "busy", "travel", "altitude"]
LEVELS = ["points", "power", "pace", "talent", "talent_change", "rest", "busy"]
# How far one game moves a team's power rating, and how much of it lasts to next season.
POWER_STEP = 0.03
POWER_CARRY = 0.75
LEAGUE_SCORING = 113.0  # points per 100 possessions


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
        .agg(
            talent=(value * minutes).sum() / minutes.sum() * 240,
            plus_minus=(x("x_plus_minus") * minutes).sum() / minutes.sum() * 5,
        )
        .sort("game_id", "team_id")
    )


def power_ratings(games: pl.DataFrame) -> Floats:
    """Offence and defence of both teams before each game, adjusted for past opponents.

    Points per 100 possessions against the league average, updated after each day by a
    small share of the miss, as in Elo. Columns: home offence, home points allowed, away
    offence, away points allowed. `games` holds one home row per game, in date order.
    """
    attack: dict[int, float] = {}
    allow: dict[int, float] = {}
    seen: dict[int, int] = {}
    result = np.zeros((len(games), 4))
    updates: list[tuple[int, int, float, float]] = []
    league, home_edge, today = LEAGUE_SCORING, 2.2, None
    columns = ("game_date", "season", "team_id", "opponent_id", "score", "allowed", "poss")
    for row, (day, season, home, away, score, allowed, poss) in enumerate(
        games.select(columns).iter_rows()
    ):
        if day != today:
            for h, a, home_miss, away_miss in updates:
                attack[h] += POWER_STEP * home_miss
                allow[a] += POWER_STEP * home_miss
                attack[a] += POWER_STEP * away_miss
                allow[h] += POWER_STEP * away_miss
                league += 0.005 * (home_miss + away_miss)
            updates, today = [], day
        for team in (home, away):
            if seen.get(team) != season:
                attack[team] = attack.get(team, 0.0) * POWER_CARRY
                allow[team] = allow.get(team, 0.0) * POWER_CARRY
                seen[team] = season
        result[row] = attack[home], allow[home], attack[away], allow[away]
        if poss > 0:
            home_miss = 100 * score / poss - (league + home_edge / 2 + attack[home] + allow[away])
            away_miss = 100 * allowed / poss - (league - home_edge / 2 + attack[away] + allow[home])
            updates.append((home, away, home_miss, away_miss))
    return result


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
        "plus_minus": pl.col("plus_minus"),
        "rest": pl.col("t_rest").clip(0, 3).cast(pl.Float64),
        "busy": pl.col("t_busy").cast(pl.Float64),
        "travel": pl.col("t_travel") / 1000,
        "altitude": pl.col("t_altitude"),
    }
    side = teams.select(
        "game_id", "game_date", "season", "season_type", "team_id", "opponent_id", "is_home",
        "score", "allowed", "poss", "t_game_number", **keep,
    )  # fmt: skip
    home = side.filter(pl.col("is_home"))
    away = side.filter(pl.col("is_home").not_()).select(
        "game_id", *[pl.col(name).alias(f"away_{name}") for name in keep]
    )
    games = home.join(away, on="game_id")
    games = games.sort("game_date", "game_id")
    power = power_ratings(games).sum(axis=1)
    points = (games["score"] + games["allowed"]).to_numpy().astype(float)
    pace = (games["pace"] + games["away_pace"]).to_numpy() / 2
    beyond = points - pace * (2 * LEAGUE_SCORING + power) / 100
    today = games["game_date"].cast(pl.Int64).to_numpy()
    everyone = np.zeros_like(today)

    def lately(values: Floats, half_life: float, usual: float, weight: float) -> Floats:
        """The average over all of the league's earlier games."""
        columns = np.column_stack([values, np.ones_like(values)])
        past = past_sums(everyone, today, everyone, columns, half_life, 1.0)
        return shrink(past[:, 0], past[:, 1], usual, weight)

    return games.with_columns(
        *[(pl.col(c) - pl.col(f"away_{c}")).alias(f"edge_{c}") for c in EDGES],
        *[(pl.col(c) + pl.col(f"away_{c}")).alias(f"level_{c}") for c in LEVELS if c != "power"],
        level_power=pl.Series(power),
        # Scoring across the league drifts, sometimes quickly, as officiating changes.
        league_points=pl.Series(lately(points, 14.0, 225.0, 10)),
        # The same against what the teams that played should have scored, so it reacts faster.
        league_surprise=pl.Series(lately(beyond, 7.0, 0.0, 40)),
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

    def typical(self, games: pl.DataFrame, names: list[str]) -> pl.DataFrame:
        """The same games with some features set to their average."""
        centers = dict(zip(self.features, self.center, strict=True))
        return games.with_columns([pl.lit(centers[name]).alias(name) for name in names])

    def chance_above(self, line: Floats, games: pl.DataFrame) -> Floats:
        """The chance of finishing above a half-point line."""
        result: Floats = norm.sf((line - self.predict(games)) / self.miss)
        return result


@dataclass(frozen=True)
class TeamPoints:
    """One team's points: half of the total, plus or minus half of the home margin.

    The misses of those two are unrelated on past games, so their spreads simply add up.
    """

    margin: Line
    total: Line
    home: bool

    @property
    def features(self) -> list[str]:
        return [*self.margin.features, *self.total.features]

    def predict(self, games: pl.DataFrame) -> Floats:
        margin = self.margin.predict(games)
        result: Floats = (self.total.predict(games) + (margin if self.home else -margin)) / 2
        return result

    def typical(self, games: pl.DataFrame, names: list[str]) -> pl.DataFrame:
        for line in (self.margin, self.total):
            games = line.typical(games, [name for name in names if name in line.features])
        return games

    def chance_above(self, line: Floats, games: pl.DataFrame) -> Floats:
        miss = np.hypot(self.margin.miss, self.total.miss) / 2
        result: Floats = norm.sf((line - self.predict(games)) / miss)
        return result


def fit(
    games: pl.DataFrame, target: str, features: list[str], settings: Straight | None = None
) -> Line:
    settings = settings or Straight()
    features = [name for name in features if name not in settings.without]
    x = games.select(features).to_numpy()
    y = games[target].to_numpy().astype(float)
    weights = recency_weights(games, settings.half_life_days)
    center = np.average(x, axis=0, weights=weights)
    scale = np.maximum(x.std(axis=0), 1e-6)
    z = (x - center) / scale
    intercept = float(np.average(y, weights=weights))
    slopes = np.linalg.solve(
        (z * weights[:, None]).T @ z + settings.caution * np.eye(z.shape[1]),
        (z * weights[:, None]).T @ (y - intercept),
    )
    residual = y - intercept - z @ slopes
    miss = float(np.sqrt(np.average(residual**2, weights=weights)))
    return Line(features, center, scale, intercept, slopes, miss)


MARGIN_FEATURES = [f"edge_{name}" for name in EDGES]
TOTAL_FEATURES = [f"level_{name}" for name in LEVELS] + [
    "level_playoffs",
    "league_points",
    "league_surprise",
]
