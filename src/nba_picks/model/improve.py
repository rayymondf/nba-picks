"""Look for a better recipe while nobody is using the computer.

Each night the recipe in use is changed at random, many times. A changed version must win
twice on games it was not trained on. First on four stretches of past seasons, by more than
luck could explain. Then the best of the night, and only that one, on this season's latest
games, which took no part in choosing it. Sportsbook prices are never looked at.
"""

import logging
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from nba_picks.model import evaluate, players
from nba_picks.model import recipe as recipes
from nba_picks.model.features import build, with_combos
from nba_picks.model.history import Floats
from nba_picks.model.recipe import Recipe, Trees, write_json
from nba_picks.stats import matchups, tables
from nba_picks.workers import pool as worker_pool

log = logging.getLogger(__name__)
BLOCK = timedelta(days=40)
BLOCKS = 4
CONFIRM = timedelta(days=45)
MIN_CONFIRM_ROWS = 1500
# In standard errors. A night tries about a hundred versions, and luck alone puts the best
# of a hundred near 2.5.
CLEAR_WIN = 3.0
CONFIRMED = 1.0
MAX_TREES = 4
SHOWN = 8

LEAVES = (7, 15, 23, 31, 47)
MIN_DATA = (200, 400, 800, 1600)
RATES = (0.04, 0.06, 0.08, 0.11)
SHARES = (0.25, 0.4, 0.6)
PENALTIES = (5.0, 20.0, 60.0)
HALF_LIVES = (365.0, 540.0, 730.0, 1100.0, 1800.0)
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


def _other[T](random: np.random.Generator, choices: tuple[T, ...], now: T) -> T:
    left = [each for each in choices if each != now]
    return left[int(random.integers(len(left)))]


def _limited(rounds: float) -> int:
    return max(40, min(500, round(rounds)))


def _change_trees(random: np.random.Generator, trees: Trees) -> tuple[Trees, str]:
    match int(random.integers(7)):
        case 0:
            leaves = _other(random, LEAVES, trees.leaves)
            words = "more detailed trees" if leaves > trees.leaves else "simpler trees"
            return replace(trees, leaves=leaves), words
        case 1:
            least = _other(random, MIN_DATA, trees.min_data)
            words = "needs more" if least > trees.min_data else "needs fewer"
            return replace(trees, min_data=least), f"{words} games to see a pattern"
        case 2:
            rate = _other(random, RATES, trees.rate)
            rounds = _limited(trees.rounds * trees.rate / rate)
            words = "faster" if rate > trees.rate else "slower"
            return replace(trees, rate=rate, rounds=rounds), f"learns {words}"
        case 3:
            longer = bool(random.integers(2))
            rounds = _limited(trees.rounds * (1.35 if longer else 0.74))
            return replace(trees, rounds=rounds), f"{'more' if longer else 'fewer'} trees"
        case 4:
            share = _other(random, SHARES, trees.features)
            words = "more" if share > trees.features else "fewer"
            return replace(trees, features=share), f"each tree sees {words} factors"
        case 5:
            l2 = _other(random, PENALTIES, trees.l2)
            return replace(trees, l2=l2), f"{'more' if l2 > trees.l2 else 'less'} cautious trees"
        case _:
            words = "carefully chosen splits" if trees.extra else "random splits"
            return replace(trees, extra=not trees.extra), words


def mutate(recipe: Recipe, random: np.random.Generator) -> tuple[Recipe, str]:
    """One random change, and what it is in plain words."""
    trees = list(recipe.trees)
    at = int(random.integers(len(trees)))
    pick = random.random()
    if pick < 0.12:
        share = round(float(recipe.simple_share + random.choice([-0.1, 0.1])), 2)
        share = min(0.6, max(0.0, share))
        words = "more" if share > recipe.simple_share else "less"
        return replace(recipe, simple_share=share), f"{words} weight on the straight-line model"
    if pick < 0.24:
        half_life = _other(random, HALF_LIVES, recipe.half_life_days)
        words = "less" if half_life > recipe.half_life_days else "more"
        return replace(recipe, half_life_days=half_life), f"{words} focus on recent seasons"
    if pick < 0.36 and len(trees) < MAX_TREES:
        added, words = _change_trees(random, trees[at])
        return replace(recipe, trees=(*trees, added)), f"one more set of trees, {words}"
    if pick < 0.44 and len(trees) > 1:
        del trees[at]
        return replace(recipe, trees=tuple(trees)), "one set of trees fewer"
    trees[at], words = _change_trees(random, trees[at])
    return replace(recipe, trees=tuple(trees)), words


def losses(path: Path, recipe: Recipe, block: Block) -> pl.DataFrame:
    """Train on everything before the block, then add up each player game's mistakes in it."""
    rows = pl.scan_parquet(path)
    day = pl.col("game_date")
    model = players.train(rows.filter(day < block[0]).collect(), recipe, small=False)
    test = rows.filter(day.is_between(*block, closed="left") & evaluate.RATED).collect()
    expected = model.predict(test)
    total = np.zeros(len(test))
    for stat, line, possible in evaluate.lines(test):
        chance = np.clip(model.chance_over(stat, line, expected), 0.001, 0.999)
        won = test[stat].to_numpy() > line
        total -= np.where(possible, np.log(np.where(won, chance, 1 - chance)), 0.0)
    return test.select("game_id", "player_id").with_columns(loss=pl.Series(total))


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


def _load(data_dir: Path, first_season: int, season: int) -> pl.DataFrame:
    seasons = list(range(first_season, season + 1))
    box = tables.load_box(data_dir, seasons)
    shots, schedule = (tables.load(data_dir, name, seasons) for name in ("shots", "schedule"))
    rows = with_combos(build(box, shots, schedule, matchups.load(data_dir, seasons)).players)
    baselines = evaluate.add_baselines(rows)
    return rows.join(baselines, on=["game_id", "player_id"], how="left").filter(pl.col("played"))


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
) -> dict[str, Any]:
    """Try versions until the time is up, keep a proven one, and write the report."""
    recipe, folder = recipes.load(data_dir), data_dir / "training"
    folder.mkdir(parents=True, exist_ok=True)
    rows = _load(data_dir, first_season, season)
    path = folder / "rows.parquet"
    rows.write_parquet(path)
    chosen = blocks(rows, season, night)
    newest = rows["game_date"].max()
    assert isinstance(newest, date)
    latest = (newest - CONFIRM, newest + timedelta(days=1))
    if len(chosen) < BLOCKS:
        raise ValueError("training needs two full past seasons")
    enough = len(rows.filter(pl.col("game_date").is_between(*latest) & evaluate.RATED))
    random = np.random.default_rng(int(datetime.now(UTC).timestamp()))
    # Results only compare within one night, on the same games, against the same recipe.
    basis, progress = [str(night), str(newest), repr(recipe)], folder / "progress.json"
    tried = load_progress(progress, basis)
    if tried:
        log.info("going on after %s versions tested before the restart", len(tried))
    seen = {recipe, *(each.recipe for each in tried)}
    history = _previous(folder / "report.json").get("history", [])

    with worker_pool(workers) as pool:

        def run(version: Recipe, where: list[Block]) -> list[pl.DataFrame]:
            jobs = [pool.submit(losses, path, version, block) for block in where]
            return [job.result() for job in jobs]

        season_now = pool.submit(this_season, path, recipe, latest)
        current = run(recipe, chosen)

        def report(finished: bool, kept: Tried | None = None) -> dict[str, Any]:
            used = kept.recipe if kept else recipe
            best = sorted(tried, key=lambda each: -each.gain.share)[:SHOWN]
            content = {
                "name": f"model {used.version}",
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
                "season": season_now.result(),
            }  # fmt: skip
            write_json(folder / "report.json", content)
            return content

        report(finished=False)
        while datetime.now(UTC) < until:
            leader = max(tried, key=lambda each: each.gain.strength, default=None)
            base, words = recipe, list[str]()
            if leader and leader.gain.strength > 1 and random.random() < 0.6:
                base, words = leader.recipe, [leader.changes]
            candidate, change = mutate(base, random)
            if candidate in seen:
                continue
            seen.add(candidate)
            # Most changes make things worse, which half the games are enough to show.
            result = run(candidate, chosen[:2])
            if compare(current[:2], result).share > 0:
                result += run(candidate, chosen[2:])
            gain = compare(current[: len(result)], result)
            tried.append(Tried(candidate, ", ".join([*words, change]), gain))
            log.info("%s: %+.3f%% (%s)", len(tried), 100 * gain.share, tried[-1].changes)
            save_progress(progress, basis, tried)
            report(finished=False)

        kept = None
        winner = max(tried, key=lambda each: each.gain.strength, default=None)
        if winner and winner.gain.strength >= CLEAR_WIN and enough >= MIN_CONFIRM_ROWS:
            check = compare(run(recipe, [latest]), run(winner.recipe, [latest]))
            log.info("latest games: %+.3f%%, %.1f errors", 100 * check.share, check.strength)
            if check.strength >= CONFIRMED:
                major, minor = recipe.version.split(".")
                kept = replace(
                    winner, recipe=replace(winner.recipe, version=f"{major}.{int(minor) + 1}")
                )
                tried[tried.index(winner)] = kept
                recipes.save(data_dir, kept.recipe)
                history.append(
                    {"version": kept.recipe.version, "day": night, "changes": kept.changes,
                     "gain": kept.gain.share, "latest_games": check.share}
                )  # fmt: skip
        content = report(finished=True, kept=kept)
    path.unlink(missing_ok=True)
    progress.unlink(missing_ok=True)
    return content


def _previous(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = recipes.read_json(path)
    return result


def this_season(path: Path, recipe: Recipe, block: Block) -> dict[str, Any]:
    """How the recipe in use does on the latest games, against each player's own average."""
    rows = pl.read_parquet(path)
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
