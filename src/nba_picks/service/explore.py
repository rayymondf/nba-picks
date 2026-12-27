"""What the interactive screens need: a player's games and chances, and how fresh things are."""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from nba_picks.model import recipe as recipes
from nba_picks.model.features import ALL_STATS, with_combos
from nba_picks.model.history import Floats
from nba_picks.model.recipe import read_json
from nba_picks.model.tonight import Forecast
from nba_picks.odds.models import Market
from nba_picks.rating.board import Board
from nba_picks.rating.judge import STAT_OF
from nba_picks.stats import tables
from nba_picks.stats.hoopr import current_season
from nba_picks.storage.database import Connection

GAMES_SHOWN = 20


def _games(data_dir: Path, forecast: Forecast) -> pl.DataFrame:
    """Every appearance this season and last, before the forecast's day."""
    season = current_season(forecast.day)
    seasons = [
        year
        for year in (season - 1, season)
        if tables.table_path(data_dir, "player_games", year).exists()
    ]
    if not seasons:
        raise ValueError("there are no stats yet")
    games = tables.load(data_dir, "player_games", seasons).filter(
        (pl.col("minutes") > 0) & (pl.col("game_date") < forecast.day)
    )
    return with_combos(games).sort("game_date")


def recent(
    data_dir: Path, forecast: Forecast, count: int = 10
) -> dict[int | None, dict[Market, list[int]]]:
    """Each player's last results by market, oldest first."""
    try:
        games = _games(data_dir, forecast)
    except ValueError:
        return {}
    last = (
        games.filter(pl.col("player_id").is_in(forecast.players["player_id"].implode()))
        .group_by("player_id")
        .agg(pl.col(ALL_STATS).tail(count))
    )
    return {
        row["player_id"]: {market: row[stat] for market, stat in STAT_OF.items()}
        for row in last.iter_rows(named=True)
    }


def _offered(board: Board, player_id: int) -> dict[str, dict[str, Any]]:
    """The lines sportsbooks have up for a player. Most of them use the main one."""
    books: dict[str, Counter[float]] = {stat: Counter() for stat in ALL_STATS}
    every: dict[str, set[float]] = {stat: set() for stat in ALL_STATS}
    for bet, offers in board.offers.items():
        if bet.player_id == player_id and bet.line is not None:
            stat = STAT_OF[bet.market]
            every[stat].add(bet.line)
            books[stat][bet.line] += sum(board.origins[bet, book].main for book in offers)
    return {
        stat: {
            "lines": sorted(line for line in every[stat] if line % 1),
            "main": max(counts, key=lambda line: counts[line]) if counts else None,
        }
        for stat, counts in books.items()
    }


def player(
    data_dir: Path, forecast: Forecast, board: Board, game_id: int, player_id: int
) -> dict[str, Any]:
    who = (pl.col("player_id") == player_id) & (pl.col("game_id") == game_id)
    rows = forecast.players.filter(who)
    if rows.is_empty():
        raise ValueError("that player is out or not expected to play")
    row = rows.row(0, named=True)
    names = ("minutes", *ALL_STATS)
    expected = {name: rows[f"expected_{name}"].to_numpy() for name in names}
    chances = {}
    for stat in ALL_STATS:
        top = int(max(5, np.ceil(expected[stat][0] * 2.4)))
        lines: Floats = np.arange(top, dtype=np.float64) + 0.5
        same = {name: np.full(top, values[0]) for name, values in expected.items()}
        over = forecast.models.players.chance_over(stat, lines, same)
        chances[stat] = [round(float(chance), 4) for chance in over]
    games = _games(data_dir, forecast).filter(pl.col("player_id") == player_id)
    return {
        "name": row["player_name"], "team": row["team"], "opponent": row["opponent"],
        "position": row["position"], "at_home": row["is_home"],
        "expected": {name: float(expected[name][0]) for name in names},
        "offered": _offered(board, player_id),
        # Entry n is the chance of going over n + 0.5.
        "chances": chances,
        "games": games.tail(GAMES_SHOWN)
        .select("game_date", "opponent", "is_home", "minutes", *ALL_STATS)
        .to_dicts(),
    }  # fmt: skip


def game(forecast: Forecast, game_id: int) -> dict[str, float]:
    row = forecast.games.filter(pl.col("game_id") == game_id)
    return {
        "expected_margin": float(forecast.models.margin.predict(row)[0]),
        "expected_total": float(forecast.models.total.predict(row)[0]),
    }


def freshness(data_dir: Path, connection: Connection) -> dict[str, Any]:
    """When each source last answered, and how much it holds."""
    seasons = sorted(
        int(path.stem) for path in (data_dir / "tables" / "schedule").glob("*.parquet")
    )
    newest, count = None, 0
    if seasons:
        done = tables.load(data_dir, "schedule", seasons[-1:]).filter(pl.col("completed"))
        newest, count = done["game_date"].max(), len(done)
    stamped = data_dir / "raw" / "player_box" / f"{seasons[-1] if seasons else 0}.json"
    polls = {
        job.split(":")[0]: {"at": at, "today": today}
        for job, at, today in connection.execute(
            "SELECT job, max(polled_at), "
            "sum(polled_at > strftime('%Y-%m-%dT%H:%M:%S', 'now', '-24 hours')) "
            "FROM poll_log WHERE error IS NULL GROUP BY job"
        )
    }
    return {
        "stats": {
            "fetched_at": json.loads(stamped.read_text())["fetched_at"]
            if stamped.exists()
            else None,
            "newest_game": newest,
            "games_this_season": count,
        },
        "polls": polls,
    }


def training(data_dir: Path) -> dict[str, Any]:
    """The nightly training's own reports: the main stats, then the other categories."""
    folder = data_dir / "training"
    others = [read_json(folder / f"report-{name}.json") for name in ("small", "games")]
    others = [report for report in others if report]
    report = read_json(folder / "report.json")
    if report or others:
        report["name"] = f"model {recipes.load(data_dir).version}"
    return report | {"others": others}


@dataclass(frozen=True)
class Jobs:
    """What the screens may see and start on the timetable."""

    upcoming: Callable[[], list[dict[str, str | datetime]]]
    running: Callable[[], bool]  # whether training is under way
    start: Callable[[str], bool]
