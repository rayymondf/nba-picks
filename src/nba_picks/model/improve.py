"""Look for a better recipe while nobody is using the computer.

The main stats, the small stats and the game results are searched side by side. Each night
the recipe in use is changed at random, many times. A changed version must win twice on
games it was not trained on. First on four stretches of past seasons, by more than luck
could explain. Then the best of the night, and only that one, on this season's latest games,
which took no part in choosing it. Sportsbook prices are never looked at.
"""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from lightgbm.basic import LightGBMError

from nba_picks.model import evaluate, players, variations
from nba_picks.model import games as game_model
from nba_picks.model import recipe as recipes
from nba_picks.model.features import SMALL_STATS, STATS, build, with_combos
from nba_picks.model.history import Floats
from nba_picks.model.recipe import Recipe, Trees, write_json
from nba_picks.stats import matchups, tables
from nba_picks.workers import pool as worker_pool

log = logging.getLogger(__name__)
BLOCK = timedelta(days=40)
BLOCKS = 4
CONFIRM = timedelta(days=45)
MIN_LATEST_ROWS = 1500
MIN_LATEST_GAMES = 150
# In standard errors. A night tries about a hundred versions, and luck alone puts the best
# of a hundred near 2.5.
CLEAR_WIN = 3.0
CONFIRMED = 1.0
# Game versions are always chosen on the same two seasons, which finds luck more easily. So
# the second win has to be clearer too, and the season before those is added to it.
GAMES_CONFIRMED = 3.0
SHOWN = 8

TEAM_LINES = (104.5, 112.5, 120.5)
SAVING = threading.Lock()
# When other programs need the memory, a test waits this many seconds and tries again.
WAIT = 120.0
PATIENCE = timedelta(minutes=30)  # how long after the end of the night it still tries
type Block = tuple[date, date]


@dataclass(frozen=True)
class Gain:
    """How much smaller the mistakes are than those of the recipe in use, as a share."""

    share: float
    error: float

    @property
    def strength(self) -> float:
        return self.share / self.error if self.error else 0.0


@dataclass(frozen=True)
class Tried:
    recipe: Recipe
    changes: str
    gain: Gain


def main_losses(folder: Path, recipe: Recipe, block: Block) -> pl.DataFrame:
    return _player_losses(folder, recipe, block, STATS)


def small_losses(folder: Path, recipe: Recipe, block: Block) -> pl.DataFrame:
    # The main trees only forecast minutes here. A quick set, the same for every version, will do.
    quick = replace(recipe.main, trees=(Trees(rounds=60),), network_share=0.0)
    return _player_losses(folder, replace(recipe, main=quick), block, SMALL_STATS)


def _player_losses(folder: Path, recipe: Recipe, block: Block, stats: list[str]) -> pl.DataFrame:
    """Train on everything before the block, then add up each player game's mistakes in it."""
    rows = pl.scan_parquet(folder / "rows.parquet")
    day = pl.col("game_date")
    # The other columns would only fill the memory, and up to four of these run at once.
    needed = pl.col("^x_.*$", "played", "minutes", "game_date", "defender_threes", *stats)
    past = rows.filter(day < block[0]).select(needed)
    model = players.train(past.collect(), recipe, targets=stats)
    test = rows.filter(day.is_between(*block, closed="left") & evaluate.RATED).collect()
    expected = model.predict(test)
    total = np.zeros(len(test))
    for stat, line, possible in evaluate.lines(test, stats):
        chance = np.clip(model.chance_over(stat, line, expected), 0.001, 0.999)
        won = test[stat].to_numpy() > line
        total -= np.where(possible, np.log(np.where(won, chance, 1 - chance)), 0.0)
    return test.select("game_id", "player_id").with_columns(loss=pl.Series(total))


def game_losses(folder: Path, recipe: Recipe, block: Block) -> pl.DataFrame:
    """The same for the points of both teams, which follow from the margin and the total."""
    games = pl.read_parquet(folder / "games.parquet")
    past = games.filter(pl.col("game_date") < block[0])
    test = games.filter(pl.col("game_date").is_between(*block, closed="left"))
    margin = game_model.fit(past, "margin", game_model.MARGIN_FEATURES, recipe.margin)
    points = game_model.fit(past, "total", game_model.TOTAL_FEATURES, recipe.total)
    total = np.zeros(len(test))
    for team, home in (("score", True), ("allowed", False)):
        model = game_model.TeamPoints(margin, points, home)
        for line in TEAM_LINES:
            chance = np.clip(model.chance_above(np.full(len(test), line), test), 0.001, 0.999)
            won = test[team].to_numpy() > line
            total -= np.log(np.where(won, chance, 1 - chance))
    return test.select("game_id", player_id=pl.lit(0)).with_columns(loss=pl.Series(total))


def patiently[T](job: Callable[[], T], until: datetime) -> T:
    """Do it, and wait for memory if somebody is using the computer for something big."""
    while True:
        try:
            return job()
        except (MemoryError, LightGBMError) as error:
            short = isinstance(error, MemoryError) or "alloc" in str(error)
            if not short or datetime.now(UTC) >= until:
                raise
            log.warning("not enough free memory, trying again in %.0f seconds", WAIT)
            time.sleep(WAIT)


@dataclass(frozen=True)
class Area:
    """A part of the recipe that is searched on its own."""

    name: str
    title: str
    parts: tuple[str, ...]  # what it may change in the recipe
    change: Callable[[Recipe, np.random.Generator], tuple[Recipe, str]]
    losses: Callable[[Path, Recipe, Block], pl.DataFrame]
    confirmed: float = CONFIRMED
    # The quicker a version is to test, the more it needs a limit. Thousands of tries find luck.
    most: int = 150

    def report(self, folder: Path) -> Path:
        return folder / ("report.json" if self is MAIN else f"report-{self.name}.json")


MAIN = Area(
    "main", "Points, rebounds, assists and threes", ("main",), variations.main_stats, main_losses
)
SMALL = Area(
    "small", "Steals, blocks and turnovers", ("small",), variations.small_stats, small_losses
)
GAMES = Area(
    "games", "Team totals, winners and spreads", ("margin", "total"), variations.games,
    game_losses, GAMES_CONFIRMED, most=100,
)  # fmt: skip
AREAS = (MAIN, SMALL, GAMES)


def compare(ours: list[pl.DataFrame], theirs: list[pl.DataFrame]) -> Gain:
    """`theirs` against `ours`. Players in one game share its luck, so games are the unit."""
    both = pl.concat(ours).join(
        pl.concat(theirs), on=["game_id", "player_id"], suffix="_new", validate="1:1"
    )
    games = both.group_by("game_id").agg(
        gain=(pl.col("loss") - pl.col("loss_new")).sum(), loss=pl.col("loss").sum()
    )
    gain: Floats = games["gain"].to_numpy()
    total = float(games["loss"].sum())
    return Gain(float(gain.sum()) / total, float(gain.std() * np.sqrt(len(gain))) / total)


def halves(games: pl.DataFrame, season: int) -> list[Block]:
    """Both halves of the last two full seasons. There are too few games to use only a part."""
    result = []
    for year in (season - 2, season - 1):
        days = games.filter(pl.col("season") == year)["game_date"].sort()
        if len(days):
            middle, end = days[len(days) // 2], days[-1] + timedelta(days=1)
            result += [(days[0], middle), (middle, end)]
    return result


def _unseen(games: pl.DataFrame, season: int) -> list[Block]:
    """The whole of a season, if there is an earlier one to learn from."""
    days = games.filter(pl.col("season") == season)["game_date"].sort()
    before = games.filter(pl.col("season") < season)
    return [(days[0], days[-1] + timedelta(days=1))] if len(days) and len(before) else []


def blocks(rows: pl.DataFrame, season: int, night: date) -> list[Block]:
    """Tonight's four stretches of the last two full seasons. They differ every night."""
    random = np.random.default_rng(night.toordinal())
    result = []
    for year in (season - 2, season - 1):
        days = rows.filter(pl.col("season") == year)["game_date"]
        first, last = days.min(), days.max()
        if not isinstance(first, date) or not isinstance(last, date):
            continue
        # Players need a month of games before they are rated.
        start = first + timedelta(days=30)
        half = max(1, ((last - start) // 2 - BLOCK).days)
        for part in range(BLOCKS // 2):
            begins = start + part * ((last - start) // 2) + timedelta(int(random.integers(half)))
            result.append((begins, begins + BLOCK))
    return result


def _load(data_dir: Path, first_season: int, season: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    seasons = list(range(first_season, season + 1))
    box = tables.load_box(data_dir, seasons)
    shots, schedule = (tables.load(data_dir, name, seasons) for name in ("shots", "schedule"))
    features = build(box, shots, schedule, matchups.load(data_dir, seasons))
    rows = with_combos(features.players)
    baselines = evaluate.add_baselines(rows)
    rows = rows.join(baselines, on=["game_id", "player_id"], how="left").filter(pl.col("played"))
    return rows, game_model.build(features).filter(pl.col("t_game_number") >= 5)


def save_progress(path: Path, basis: list[str], tried: list[Tried]) -> None:
    write_json(path, {"basis": basis, "tried": [asdict(each) for each in tried]})


def load_progress(path: Path, basis: list[str]) -> list[Tried]:
    """What was tested before a restart, if it was the same night, games and recipe."""
    try:
        saved = recipes.read_json(path)
        if saved.get("basis") != basis:
            return []
        return [
            Tried(recipes.from_dict(each["recipe"]), each["changes"], Gain(**each["gain"]))
            for each in saved["tried"]
        ]
    except (ValueError, TypeError, KeyError):
        return []


def train_until(
    data_dir: Path, first_season: int, season: int, night: date, until: datetime, workers: int
) -> list[dict[str, Any]]:
    """Search every area at once until the time is up. Returns their reports.

    Most versions are tested on two stretches, which alone would leave half the workers idle.
    """
    folder = data_dir / "training"
    folder.mkdir(parents=True, exist_ok=True)
    rows, games = _load(data_dir, first_season, season)
    rows.write_parquet(folder / "rows.parquet")
    games.write_parquet(folder / "games.parquet")
    newest = rows["game_date"].max()
    assert isinstance(newest, date)
    latest = (newest - CONFIRM, newest + timedelta(days=1))
    chosen = {GAMES: halves(games, season)}
    chosen |= dict.fromkeys((MAIN, SMALL), blocks(rows, season, night))
    if any(len(each) < BLOCKS for each in chosen.values()):
        raise ValueError("training needs two full past seasons")
    recent = pl.col("game_date").is_between(*latest)
    proof = {GAMES: _unseen(games, season - 3)}
    if len(games.filter(recent)) >= MIN_LATEST_GAMES:
        proof[GAMES].append(latest)
    enough = len(rows.filter(recent & evaluate.RATED)) >= MIN_LATEST_ROWS
    proof |= dict.fromkeys((MAIN, SMALL), [latest] if enough else [])
    with worker_pool(workers) as pool, ThreadPoolExecutor(len(AREAS)) as threads:
        searches = [
            threads.submit(
                _search, area, data_dir, night, until, pool, chosen[area], proof[area], newest
            )
            for area in AREAS
        ]
        result = [search.result() for search in searches]
    for name in ("rows.parquet", "games.parquet"):
        (folder / name).unlink(missing_ok=True)
    return result


def _search(
    area: Area,
    data_dir: Path,
    night: date,
    until: datetime,
    pool: Executor,
    chosen: list[Block],
    proof: list[Block],
    newest: date,
) -> dict[str, Any]:
    """Try versions until the time is up, keep a proven one, and write the report."""
    recipe, folder = recipes.load(data_dir), data_dir / "training"
    random = np.random.default_rng(int(datetime.now(UTC).timestamp()))
    # Results only compare within one night, on the same games, against the same recipe.
    settings = [getattr(recipe, part) for part in area.parts]
    basis, progress = (
        [str(night), str(newest), repr(settings)],
        folder / f"progress-{area.name}.json",
    )
    tried = load_progress(progress, basis)
    if tried:
        log.info("%s: going on after %s versions tested before the restart", area.name, len(tried))
    seen = {recipe, *(each.recipe for each in tried)}
    history = recipes.read_json(area.report(folder)).get("history", [])

    def run(version: Recipe, where: list[Block]) -> list[pl.DataFrame]:
        latest = until + PATIENCE
        if area is GAMES:  # takes less time than waiting for a worker
            return [
                patiently(partial(area.losses, folder, version, block), latest) for block in where
            ]
        jobs = [pool.submit(area.losses, folder, version, block) for block in where]

        def result(job: Future[pl.DataFrame], block: Block) -> pl.DataFrame:
            waiting = [job]

            def finish() -> pl.DataFrame:
                if not waiting:  # the job before ran out of memory
                    waiting.append(pool.submit(area.losses, folder, version, block))
                return waiting.pop().result()

            return patiently(finish, latest)

        return [result(job, block) for job, block in zip(jobs, where, strict=True)]

    season_now = (
        pool.submit(this_season, folder, recipe, proof[0]) if area is MAIN and proof else None
    )
    current = run(recipe, chosen)

    def report(finished: bool, kept: Tried | None = None) -> dict[str, Any]:
        used = kept.recipe if kept else recipe
        best = sorted(tried, key=lambda each: -each.gain.share)[:SHOWN]
        content = {
            "title": area.title,
            "name": f"model {used.version}",
            "night": night,
            "trained_through": newest,
            "finished_at": datetime.now(UTC),
            "finished": finished,
            "tested": len(tried),
            "tried": [
                {"name": f"Version {tried.index(each) + 1}", "changes": each.changes,
                 "gain": each.gain.share, "error": each.gain.error, "kept": each is kept}
                for each in best
            ],
            "kept": len(history),
            "history": history,
            "second": second,
        }  # fmt: skip
        if season_now and not season_now.exception():
            content["season"] = season_now.result()
        write_json(area.report(folder), content)
        return content

    second: dict[str, Any] | None = None  # how the best of the night did on other games
    report(finished=False)
    while datetime.now(UTC) < until and len(tried) < area.most:
        leader = max(tried, key=lambda each: each.gain.strength, default=None)
        base, words = recipe, list[str]()
        if leader and leader.gain.strength > 1 and random.random() < 0.6:
            base, words = leader.recipe, [leader.changes]
        candidate, change = area.change(base, random)
        if candidate in seen:
            continue
        seen.add(candidate)
        # Most changes make things worse, which half the games are enough to show.
        result = run(candidate, chosen[:2])
        if compare(current[:2], result).share > 0:
            result += run(candidate, chosen[2:])
        gain = compare(current[: len(result)], result)
        tried.append(Tried(candidate, ", ".join([*words, change]), gain))
        log.info("%s %s: %+.3f%% (%s)", area.name, len(tried), 100 * gain.share, tried[-1].changes)
        save_progress(progress, basis, tried)
        report(finished=False)

    kept = None
    winner = max(tried, key=lambda each: each.gain.strength, default=None)
    if winner and winner.gain.strength >= CLEAR_WIN and proof:
        check = compare(run(recipe, proof), run(winner.recipe, proof))
        log.info(
            "%s, second test: %+.3f%%, %.1f errors", area.name, 100 * check.share, check.strength
        )
        second = {"gain": check.share, "passed": check.strength >= area.confirmed}
        if second["passed"]:
            kept = replace(winner, recipe=_put_to_use(data_dir, area, winner.recipe))
            tried[tried.index(winner)] = kept
            history.append(
                {"version": kept.recipe.version, "day": night, "changes": kept.changes,
                 "gain": kept.gain.share, "latest_games": check.share}
            )  # fmt: skip
    content = report(finished=True, kept=kept)
    progress.unlink(missing_ok=True)
    return content


def _put_to_use(data_dir: Path, area: Area, winner: Recipe) -> Recipe:
    """Save this area's part of the recipe. Another search may have changed the rest."""
    with SAVING:
        now = recipes.load(data_dir)
        parts = {part: getattr(winner, part) for part in area.parts}
        recipe = replace(now, **parts, version=now.next())
        recipes.save(data_dir, recipe)
    return recipe


def this_season(folder: Path, recipe: Recipe, block: Block) -> dict[str, Any]:
    """How the recipe in use does on the latest games, against each player's own average."""
    rows = pl.read_parquet(folder / "rows.parquet")
    past = rows.filter(pl.col("game_date") < block[0])
    test = rows.filter(pl.col("game_date").is_between(*block, closed="left") & evaluate.RATED)
    if test.is_empty():
        return {"games": 0, "better_by": {}}
    bets = evaluate.player_bets(players.train(past, recipe), past, test)
    summary = evaluate.Result(pl.concat(bets)).summary()
    return {
        "games": len(test),
        "better_by": dict(summary.select("market", "better_by").iter_rows()),
    }
