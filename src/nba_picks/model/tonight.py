"""Predict a day's games with the newest stats, injuries and lineups."""

import logging
import os
import pickle
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from nba_picks import TRAINED_BY
from nba_picks.files import replacing
from nba_picks.model import factors, players, starters
from nba_picks.model import games as game_model
from nba_picks.model import recipe as recipes
from nba_picks.model.deflections import recent_deflections
from nba_picks.model.features import ALL_STATS, AVAILABLE, Features, build
from nba_picks.model.history import Floats
from nba_picks.model.recipe import Recipe
from nba_picks.stats import details, early, matchups, tables
from nba_picks.stats.names import nickname, plain_name

log = logging.getLogger(__name__)
ROSTER_DAYS = 21
UNIFORM_GAMES = 3  # a reserve who was in uniform for none of these is not expected tonight
REGULAR_MINUTES = 10  # but someone who usually plays this much may be back


@dataclass(frozen=True)
class News:
    """Who cannot play and who starts, by plain name. `known` is false without a feed."""

    known: bool = False
    out: frozenset[str] = frozenset()
    uncertain: frozenset[str] = frozenset()
    # Uncertain at any time since the evening before the game, even if cleared by now.
    doubted: frozenset[str] = frozenset()
    starters: frozenset[str] = frozenset()  # announced, or only expected by the feed
    confirmed: frozenset[str] = frozenset()  # starters named by their own team
    # Each player's team by its last word, for those traded since their last game.
    teams: Mapping[str, str] = field(default_factory=dict)


# Until a team names its five, the feed's guess and ours count the same. On December 27, 2026
# the average was closer to the real five than either, in the last hours before the games.
FEED_SHARE = 0.5
# Extra models, each trained on a random half of the games. How much they disagree with
# the full model shows how far it can be trusted.
HALVES = 8
CORES = os.cpu_count() or 1


@dataclass(frozen=True)
class Models:
    trained_through: date
    players: players.PlayerModel
    margin: game_model.Line
    total: game_model.Line
    recipe: Recipe
    app: str = TRAINED_BY  # the version of the app that trained them
    halves: list["Models"] = field(default_factory=list)


@dataclass(frozen=True)
class Forecast:
    """Everything needed to price any bet on the day's games."""

    day: date
    models: Models
    players: pl.DataFrame
    games: pl.DataFrame
    schedule: pl.DataFrame  # the day's games, with team names
    news: News
    days_behind: int
    # Expected minutes and stats, one value per row of `players`: from the full model, from
    # each half model, and from the full model with one group of factors made typical.
    expected: dict[str, Floats]
    half_expected: list[dict[str, Floats]]
    without: dict[str, dict[str, Floats]]
    # Chances already worked out, by row of `players`, stat and whole number to go over.
    # Prices change every few minutes but these do not, so each is worked out only once.
    known: dict[tuple[int, str, int], Floats] = field(default_factory=dict, compare=False)
    # Whole judgments, by bet. See `rating/judge.py`.
    judged: dict[Any, Any] = field(default_factory=dict, compare=False)

    @cached_property
    def people(self) -> dict[tuple[int, int], tuple[int, dict[str, Any]]]:
        """Each player's row number and facts, by game and player."""
        facts = ["game_id", "player_id", "player_name", "plain", "is_home", "x_games", "x_days_off",
                 "start", "five_known"]  # fmt: skip
        rows = self.players.select(*facts, *[f"expected_{name}" for name in self.expected])
        return {
            (row["game_id"], row["player_id"]): (number, row)
            for number, row in enumerate(rows.iter_rows(named=True))
        }

    @cached_property
    def matchups(self) -> dict[int, dict[str, Any]]:
        return {row["game_id"]: row for row in self.schedule.iter_rows(named=True)}

    def player_chance(self, player_id: int, stat: str, line: float) -> float:
        """Chance of going over, if the player plays."""
        row = self.players.filter(pl.col("player_id") == player_id)
        expected = {name: row[f"expected_{name}"].to_numpy() for name in ("minutes", *ALL_STATS)}
        return float(self.models.players.chance_over(stat, np.array([line]), expected)[0])

    def home_wins_by_more_than(self, game_id: int, points: float) -> float:
        row = self.games.filter(pl.col("game_id") == game_id)
        return float(self.models.margin.chance_above(np.array([points]), row)[0])


def train(features: Features, recipe: Recipe) -> Models:
    games = game_model.build(features).filter(pl.col("t_game_number") >= 5)
    full = _train(features.players, games, recipe)
    # One set of trees is enough to see how much the forecast hangs on which games it saw.
    quick = replace(
        recipe,
        main=replace(recipe.main, trees=recipe.main.trees[:1], network_share=0.0),
        small=replace(recipe.small, trees=recipe.small.trees[:1]),
    )
    ids = games["game_id"].unique().sort()

    halves = []
    for seed in range(HALVES):
        chosen = pl.col("game_id").is_in(ids.sample(fraction=0.5, seed=seed).to_list())
        halves.append(_train(features.players.filter(chosen), games.filter(chosen), quick))
    return replace(full, halves=halves)


def _train(rows: pl.DataFrame, games: pl.DataFrame, recipe: Recipe) -> Models:
    return Models(
        trained_through=rows["game_date"].max(),  # type: ignore[arg-type]
        players=players.train(rows, recipe, threads=CORES),
        margin=game_model.fit(games, "margin", game_model.MARGIN_FEATURES, recipe.margin),
        total=game_model.fit(games, "total", game_model.TOTAL_FEATURES, recipe.total),
        recipe=recipe,
    )


def expected_in_uniform(past: pl.DataFrame) -> list[int]:
    """Regulars, and the reserves who were on their team's list lately.

    A team has more players under contract than it may put in uniform, and the injury feed
    does not say who is with the second team. Counting them all takes minutes and shots from
    the regulars, so everyone was forecast too low.
    """
    games = past.select("team_id", "game_id", "game_date").unique().sort("game_date", "game_id")
    latest = games.group_by("team_id").tail(UNIFORM_GAMES)
    listed = past.filter(AVAILABLE).join(latest, on=["team_id", "game_id"], how="semi")
    usual = past.filter(pl.col("minutes") > 0).group_by("player_id").agg(pl.col("minutes").mean())
    regulars = usual.filter(pl.col("minutes") >= REGULAR_MINUTES)
    players: list[int] = pl.concat([listed["player_id"], regulars["player_id"]]).unique().to_list()
    return players


def expected_box(box: pl.DataFrame, schedule: pl.DataFrame, day: date, news: News) -> pl.DataFrame:
    """Empty box scores for the day's games, listing everyone who may play.

    Without an injury feed, anyone who missed the team's last game is taken to be out.
    """
    slate = schedule.filter(pl.col("game_date") == day)
    sides = pl.concat(
        [
            slate.select(
                "game_id", "season", "season_type", "game_date",
                team_id=pl.col(own), opponent_id=pl.col(other), is_home=pl.lit(own == "home_id"),
            )
            for own, other in (("home_id", "away_id"), ("away_id", "home_id"))
        ]
    )  # fmt: skip
    season = slate["season"].max()
    past = box.filter((pl.col("game_date") < day) & (pl.col("season") == season))
    latest = past.group_by("team_id").agg(last_game=pl.col("game_date").max())
    names = past.group_by("team_id").agg(pl.col("team").last())
    roster = (
        past.sort("game_date")
        .unique("player_id", keep="last")
        .join(latest, on="team_id")
        .with_columns(plain=pl.col("player_name").map_elements(plain_name, return_dtype=pl.String))
        # Without a starter who was out for long, his team's five would not be complete and the
        # whole announcement would be ignored.
        .filter(
            (pl.col("game_date") >= day - timedelta(days=ROSTER_DAYS))
            | pl.col("plain").is_in(list(news.starters))
        )
        .filter(pl.col("plain").is_in(list(news.out)).not_())
        .filter(pl.lit(news.known) | (pl.col("game_date") == pl.col("last_game")))
        .filter(
            pl.col("player_id").is_in(expected_in_uniform(past))
            | pl.col("plain").is_in(list(news.starters))
        )
        .select("player_id", "player_name", "position", "team_id", "plain", "starter", "minutes")
    )
    # Someone who was traded plays for the team that lists him, not for that of his last game.
    ids = {nickname(name): team for team, name in names.iter_rows()}
    now_at = {name: ids[team] for name, team in news.teams.items() if team in ids}
    if now_at:
        roster = roster.with_columns(
            team_id=pl.col("plain").replace_strict(
                now_at, default=pl.col("team_id"), return_dtype=roster.schema["team_id"]
            )
        )
    listed = roster.filter(pl.col("plain").is_in(list(news.starters)))
    teams_named = listed.group_by("team_id").len().filter(pl.col("len") == 5)["team_id"].to_list()
    roster = roster.with_columns(
        starter=pl.when(pl.col("team_id").is_in(teams_named))
        .then(pl.col("plain").is_in(list(news.starters)))
        .otherwise(pl.col("starter"))
    ).drop("plain", "minutes")
    rows = (
        sides.join(roster, on="team_id")
        .join(names, on="team_id")
        .join(names.rename({"team_id": "opponent_id", "team": "opponent"}), on="opponent_id")
        .with_columns(
            did_not_play=pl.lit(False), reason=pl.lit("COACH'S DECISION"), complete=pl.lit(True)
        )
    )
    empty = [name for name in box.columns if name not in rows.columns]
    return rows.with_columns([pl.lit(0).cast(box.schema[c]).alias(c) for c in empty]).select(
        [pl.col(c).cast(box.schema[c]) for c in box.columns]
    )


def start_chances(box: pl.DataFrame, coming: pl.DataFrame, news: News) -> pl.DataFrame:
    """Everyone's chance to start: 1 or 0 once his team has named its five."""
    side = pl.struct("game_id", "team_id")
    rows = (
        coming.select("game_id", "team_id", "player_id", "player_name")
        .with_columns(plain=pl.col("player_name").map_elements(plain_name, return_dtype=pl.String))
        .with_columns(
            named=pl.col("plain").is_in(list(news.confirmed)).cast(pl.Float64),
            listed=pl.col("plain").is_in(list(news.starters)).cast(pl.Float64),
        )
        .with_columns(
            five_known=pl.col("named").sum().over(side) == 5,
            five_listed=pl.col("listed").sum().over(side).is_between(4, 6),
        )
    )
    if rows["five_known"].all():
        return rows.select("game_id", "player_id", "five_known", start="named")
    ours = starters.chances(box, coming, threads=CORES)
    mixed = FEED_SHARE * pl.col("listed") + (1 - FEED_SHARE) * pl.col("start")
    return (
        rows.join(ours, on=["game_id", "player_id"], how="left", maintain_order="left")
        .with_columns(pl.col("start").fill_null(0.0))
        .select(
            "game_id",
            "player_id",
            "five_known",
            start=pl.when("five_known")
            .then("named")
            .when("five_listed")
            .then(mixed)
            .otherwise("start"),
        )
    )


def predict(model: players.PlayerModel, rows: pl.DataFrame) -> dict[str, Floats]:
    """What to expect from everyone, weighing his numbers as a starter and from the bench."""
    likely = model.predict(rows)
    share = rows["as_listed"].to_numpy()
    if (share == 1).all():
        return likely
    other = model.predict(
        rows.with_columns(
            x_starter=1 - pl.col("x_starter"), x_minutes_in_role=pl.col("minutes_in_other_role")
        )
    )
    return {name: share * likely[name] + (1 - share) * other[name] for name in likely}


def forecast(
    data_dir: Path, seasons: list[int], day: date, news: News, days_behind: int = 0
) -> Forecast:
    """`days_behind` is how many days of finished games the stats are still missing."""
    schedule = tables.load(data_dir, "schedule", seasons)
    nights = early.nights(data_dir, schedule)
    box, schedule = early.add(data_dir, tables.load_box(data_dir, seasons), schedule)
    box = box.filter(pl.col("game_date") < day)
    shots = tables.load(data_dir, "shots", seasons).filter(pl.col("game_date") < day)
    coming = expected_box(box, schedule, day, news)
    if coming.is_empty():
        raise ValueError(f"no NBA games on {day}")
    chances = start_chances(box, coming, news)
    five = pl.col("start").rank("ordinal", descending=True).over("game_id", "team_id") <= 5
    coming = (
        coming.join(chances, on=["game_id", "player_id"], how="left", maintain_order="left")
        .with_columns(starter=five)
        .drop("start", "five_known")
    )
    features = build(pl.concat([box, coming]), shots, schedule, matchups.load(data_dir, seasons))
    past = Features(
        features.players.filter(pl.col("game_date") < day),
        features.games.filter(pl.col("game_date") < day),
    )
    newest: date = box["game_date"].max()  # type: ignore[assignment]
    # The full stats of a night have small corrections, so the morning trains again.
    name = f"{newest} early.pkl" if newest in nights else f"{newest}.pkl"
    models = _saved_or_trained(data_dir / "models" / name, past, recipes.load(data_dir))
    rows = (
        features.players.filter(pl.col("game_date") == day)
        .with_columns(plain=pl.col("player_name").map_elements(plain_name, return_dtype=pl.String))
        .with_columns(doubted=pl.col("plain").is_in(list(news.doubted)))
        .join(
            recent_deflections(box, details.read(data_dir, seasons[-1]), day),
            on="player_id",
            how="left",
            maintain_order="left",
        )
        .with_columns(pl.col("shown_minutes", "shown_steals").fill_null(0.0))
        .join(chances, on=["game_id", "player_id"], how="left", maintain_order="left")
        # The chance that he has the role, starter or bench, that `rows` gives him.
        .with_columns(as_listed=(1 - pl.col("x_starter") - pl.col("start")).abs())
    )
    expected = predict(models.players, rows)
    return Forecast(
        day=day,
        models=models,
        players=rows.with_columns(
            [pl.Series(f"expected_{name}", values) for name, values in expected.items()]
        ),
        games=game_model.build(features).filter(pl.col("game_date") == day),
        schedule=schedule.filter(pl.col("game_date") == day),
        news=news,
        days_behind=days_behind,
        expected=expected,
        half_expected=[predict(half.players, rows) for half in models.halves],
        without={
            name: predict(models.players, changed)
            for name, changed in factors.swaps(rows, models.players.typical).items()
        },
    )


def _saved_or_trained(path: Path, past: Features, recipe: Recipe) -> Models:
    """Train again for new results, a new recipe, a new version of the app, or when the files
    on who guarded whom were turned on or off."""
    guarded = bool((past.players["defender_threes"] != 0).any())
    if path.exists():
        saved: Models | None = None
        try:
            saved = pickle.loads(path.read_bytes())
        except Exception as error:  # damaged files fail in many ways, and training again is safe
            log.warning("the saved model could not be read: %s", type(error).__name__)
        if (
            saved is not None
            and getattr(saved, "app", None) == TRAINED_BY
            and saved.recipe == recipe
            and (saved.players.defender_effect != 0) == guarded
            and len(saved.halves) == HALVES
        ):
            return saved
    models = train(past, recipe)
    with replacing(path) as draft:
        draft.write_bytes(pickle.dumps(models))
    for old in path.parent.glob("*.pkl"):
        if old != path:
            old.unlink()
    log.info("trained on games through %s", models.trained_through)
    return models
