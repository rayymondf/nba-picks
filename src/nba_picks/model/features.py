"""One row per player per game, describing what was known before tip-off.

Tonight's games go through the same code as past ones: add everyone available with an
empty box score, and leave out anyone ruled out. Averages stop before each game's day,
so a game's own result never reaches its features. Who stayed on the bench by the coach's
choice is part of the result, so those players keep their rows (`played` is false).
"""

from dataclasses import dataclass

import numpy as np
import polars as pl

from nba_picks.model.arenas import TABLE, distance_km
from nba_picks.model.defenders import defender_threes
from nba_picks.model.history import Floats, Ints, past_sums, shrink

STATS = ["pts", "reb", "ast", "fg3m"]
# Rare events, mostly luck on any one night, so a much smaller model predicts them as well.
SMALL_STATS = ["stl", "blk", "tov"]
# Bets on several stats added together.
COMBOS = {
    "pts_reb": ("pts", "reb"),
    "pts_ast": ("pts", "ast"),
    "reb_ast": ("reb", "ast"),
    "pts_reb_ast": ("pts", "reb", "ast"),
    "stl_blk": ("stl", "blk"),
}
# Ten or more in this many of points, rebounds, assists, steals and blocks. 1 if it happened.
DOUBLES = {"dd": 2, "td": 3}
ALL_STATS = (*STATS, *SMALL_STATS, *COMBOS, *DOUBLES)
# How quickly old games fade. Chosen on 2023-24 and 2024-25, see docs/EXPERIMENTS.md.
CARRY = 0.3
MINUTES_HALF_LIFE = 5.0
RATE_HALF_LIFE = {"pts": 20.0, "reb": 40.0, "ast": 12.0, "fg3m": 40.0}
TEAM_HALF_LIFE = 20.0
# Passing changes slowly, so more of last season counts.
PASSING_CARRY = 0.6
USUAL_ASSISTS = 0.065  # per minute, for someone who has hardly played

ZONES = ["rim", "paint_short", "mid", "three"]
STYLES = ["assisted", "driving", "pullup", "transition"]
GROUPS = {"PG": 0, "SG": 0, "G": 0, "SF": 1, "PF": 1, "F": 1, "C": 2}


@dataclass(frozen=True)
class Features:
    players: pl.DataFrame  # everyone available: identifiers, results and x_ columns
    games: pl.DataFrame  # one row per team per game, with t_ columns


def with_combos(box: pl.DataFrame) -> pl.DataFrame:
    """Add a column for each combined stat and for double-doubles and triple-doubles."""
    tens = pl.sum_horizontal(
        [(pl.col(stat) >= 10).cast(pl.Int64) for stat in ("pts", "reb", "ast", "stl", "blk")]
    )
    return box.with_columns(
        *[pl.sum_horizontal(parts).alias(name) for name, parts in COMBOS.items()],
        *[(tens >= least).cast(pl.Int64).alias(name) for name, least in DOUBLES.items()],
    )


def _ints(frame: pl.DataFrame, name: str) -> Ints:
    return frame[name].cast(pl.Int64).to_numpy()


def _league(day: Ints, values: Floats, group: Ints | None = None) -> Floats:
    """League totals before each day, over roughly the last season of game days.

    The first day on file has nothing before it, so it uses its own totals. The model is
    never trained or tested on that day, because its players have no history either.
    """
    group = np.zeros_like(day) if group is None else group
    result = past_sums(group, day, np.zeros_like(day), values, 80.0, 1.0)
    for g in np.unique(group):
        first = (group == g) & (day == day[group == g].min())
        result[first] = values[first].sum(axis=0)
    return result


def _shots_by(shots: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """Counts of attempts, makes and styles by zone."""
    counts = [(pl.col("zone") == zone).sum().alias(f"a_{zone}") for zone in ZONES]
    makes = [((pl.col("zone") == zone) & pl.col("made")).sum().alias(f"m_{zone}") for zone in ZONES]
    styles = [pl.col(style).sum().alias(f"s_{style}") for style in STYLES]
    return shots.filter(pl.col("heave").not_()).group_by(keys).agg(*counts, *makes, *styles)


def team_features(box: pl.DataFrame, shots: pl.DataFrame, schedule: pl.DataFrame) -> pl.DataFrame:
    """Pace, strength, defensive style and schedule for each team before each game."""
    totals = box.group_by("game_id", "season", "game_date", "team_id", "opponent_id").agg(
        pl.col("is_home").first(),
        pl.col("season_type").first(),
        pl.col("team_score").first().alias("score"),
        pl.col("opponent_score").first().alias("allowed"),
        *[pl.col(c).sum() for c in ("fga", "fta", "oreb", "dreb", "reb", "ast", "tov", "minutes")],
    )
    totals = totals.join(
        _shots_by(shots, ["game_id", "defense_id"]),
        left_on=["game_id", "team_id"],
        right_on=["game_id", "defense_id"],
        how="left",
    ).with_columns(pl.col("^[ams]_.*$").fill_null(0))
    other = totals.select(
        "game_id",
        pl.col("team_id").alias("opponent_id"),
        *[pl.col(c).alias(f"o_{c}") for c in ("fga", "fta", "oreb", "dreb", "reb", "ast", "tov")],
    )
    games = totals.join(other, on=["game_id", "opponent_id"]).sort(
        "game_date", "game_id", "team_id"
    )
    own = games["fga"] + 0.44 * games["fta"] - games["oreb"] + games["tov"]
    theirs = games["o_fga"] + 0.44 * games["o_fta"] - games["o_oreb"] + games["o_tov"]
    length = (games["minutes"] / 240).clip(1, 2)
    games = games.with_columns(
        poss=((own + theirs) / 2).cast(pl.Float64), pace=((own + theirs) / 2 / length)
    )
    games = games.with_columns(played=(pl.col("minutes") > 0).cast(pl.Float64))

    team, day, season = _ints(games, "team_id"), _ints(games, "game_date"), _ints(games, "season")
    names = [
        "played", "poss", "pace", "score", "allowed", "o_fta", "o_oreb", "o_dreb", "o_ast",
        "oreb", "dreb", "ast", "fga", "o_fga",
        *[f"a_{z}" for z in ZONES], *[f"m_{z}" for z in ZONES],
        *[f"s_{s}" for s in STYLES],
    ]  # fmt: skip
    values = games.select(names).fill_null(0).fill_nan(0).to_numpy().astype(float)
    sums = past_sums(team, day, season, values, TEAM_HALF_LIFE, CARRY)
    past = {name: sums[:, i] for i, name in enumerate(names)}
    league = _league(day, values)
    mean = {name: league[:, i] / league[:, 0] for i, name in enumerate(names)}
    n, poss = past["played"], past["poss"]
    columns: dict[str, Floats] = {
        "t_pace": shrink(past["pace"], n, mean["pace"], 5),
        "t_offense": 100 * shrink(past["score"], poss, mean["score"] / mean["poss"], 500),
        "t_defense": 100 * shrink(past["allowed"], poss, mean["allowed"] / mean["poss"], 500),
    }
    for name in ("o_fta", "o_oreb", "o_dreb", "o_ast"):
        prior = mean[name] / mean["poss"]
        columns[f"t_allows_{name[2:]}"] = 100 * shrink(past[name], poss, prior, 500)
    attempts = np.sum([past[f"a_{zone}"] for zone in ZONES], axis=0)
    league_attempts = np.sum([mean[f"a_{zone}"] for zone in ZONES], axis=0)
    for zone in ZONES:
        share = mean[f"a_{zone}"] / league_attempts
        columns[f"t_allows_{zone}_share"] = shrink(past[f"a_{zone}"], attempts, share, 300)
        rate = mean[f"m_{zone}"] / mean[f"a_{zone}"]
        columns[f"t_league_{zone}_share"] = share
        columns[f"t_league_{zone}_pct"] = rate
        # Opponents' three-point percentage is mostly luck, so it is pulled in hardest.
        strength = 800.0 if zone == "three" else 250.0
        columns[f"t_allows_{zone}_pct"] = shrink(
            past[f"m_{zone}"], past[f"a_{zone}"], rate, strength
        )
    for style in STYLES:
        share = mean[f"s_{style}"] / league_attempts
        columns[f"t_allows_{style}"] = shrink(past[f"s_{style}"], attempts, share, 300)

    # The record this season only: a team out of the race plays its regulars less.
    won = (games["score"] > games["allowed"]).to_numpy().astype(float)
    record = past_sums(team, day, season, np.column_stack([won, values[:, 0]]), 1e9, 0.0)
    columns["t_win_rate"] = shrink(record[:, 0], record[:, 1], 0.5, 8)

    games = games.with_columns([pl.Series(name, value) for name, value in columns.items()])
    games = games.join(
        schedule.select(
            "game_id", t_hour="tip_hour", t_national_tv=pl.col("national_tv").cast(pl.Float64)
        ),
        on="game_id",
        how="left",
    )
    return _with_schedule(games).select(
        "game_id", "season", "season_type", "game_date", "team_id", "opponent_id", "is_home",
        "score", "allowed", "poss", "^t_.*$",
    )  # fmt: skip


def _with_schedule(games: pl.DataFrame) -> pl.DataFrame:
    """Rest, travel and recent workload."""
    team, opponent = _ints(games, "team_id"), _ints(games, "opponent_id")
    venue = np.where(games["is_home"].to_numpy(), team, opponent)
    games = games.with_columns(venue=pl.Series(venue))
    games = games.sort("team_id", "game_date").with_columns(
        last_venue=pl.col("venue").shift(1).over("team_id"),
        last_date=pl.col("game_date").shift(1).over("team_id"),
        third_last=pl.col("game_date").shift(3).over("team_id"),
        number=pl.int_range(pl.len()).over("team_id", "season"),
    )
    here = TABLE[_ints(games, "venue")]
    before = TABLE[games["last_venue"].fill_null(games["venue"]).to_numpy()]
    return games.with_columns(
        t_rest=(pl.col("game_date") - pl.col("last_date")).dt.total_days().clip(0, 7).fill_null(7),
        t_busy=((pl.col("game_date") - pl.col("third_last")).dt.total_days() <= 5)
        .cast(pl.Int8)
        .fill_null(0),
        t_travel=pl.Series(distance_km(before, here)),
        t_clock_shift=pl.Series(np.abs(before[:, 2] - here[:, 2])),
        t_altitude=pl.Series(here[:, 3] * (_ints(games, "team_id") != _ints(games, "venue"))),
        t_game_number=pl.col("number"),
    ).sort("game_date", "game_id", "team_id")


# The source also gives this reason to everyone who did play.
AVAILABLE = (pl.col("minutes") > 0) | (
    pl.col("reason").fill_null("").str.to_uppercase() == "COACH'S DECISION"
)


def absences(box: pl.DataFrame) -> pl.DataFrame:
    """What each team is missing: the usual output of regulars who are not in the game.

    A regular is anyone who played for the team in its last ten games and averages 10 or
    more minutes. Someone who is listed but stays on the bench is not counted, because
    nobody knew that before the game.
    """
    listed = box.filter(AVAILABLE).select("game_id", "team_id", "player_id")
    order = (
        box.select("team_id", "game_id", "game_date", "season")
        .unique(["team_id", "game_id"])
        .sort("team_id", "game_date")
        .with_columns(number=pl.int_range(pl.len()).over("team_id"))
    )
    output = ["minutes", "fga", "ast", "reb", "blk", "fg3a", "pts"]
    recent = box.filter(pl.col("minutes") > 0).join(
        order.select("game_id", "team_id", "number"), on=["game_id", "team_id"]
    )
    # Average over a player's own games among the team's previous ten.
    window = (
        recent.select("team_id", "player_id", "group", "season", "number", *output)
        .with_columns(target=pl.int_ranges(pl.col("number") + 1, pl.col("number") + 11))
        .explode("target")
        .group_by("team_id", "player_id", "group", "season", "target")
        .agg([pl.col(c).mean() for c in output])
        .filter(pl.col("minutes") >= 10)
    )
    # Someone since seen on another team was traded, not hurt.
    team_by_day = recent.select("player_id", "game_date", now=pl.col("team_id")).sort("game_date")
    missing = (
        window.join(
            order.select(
                "team_id", "season", target=pl.col("number"), game="game_id", day="game_date"
            ),
            on=["team_id", "season", "target"],
        )
        .rename({"game": "game_id"})
        .join(listed, on=["game_id", "team_id", "player_id"], how="anti")
        .sort("day")
        .join_asof(
            team_by_day, left_on="day", right_on="game_date", by="player_id",
            strategy="backward", allow_exact_matches=False, check_sortedness=False,
        )
        .filter(pl.col("now") == pl.col("team_id"))
    )  # fmt: skip
    by_group = [
        pl.col("minutes").filter(pl.col("group") == g).sum().alias(f"out_minutes_{g}")
        for g in range(3)
    ]
    return missing.group_by("game_id", "team_id").agg(
        *[pl.col(c).sum().alias(f"out_{c}") for c in output],
        pl.col("fga").max().alias("out_top_fga"),
        *by_group,
    )


def build(
    box: pl.DataFrame,
    shots: pl.DataFrame,
    schedule: pl.DataFrame,
    matchups: pl.DataFrame | None = None,
) -> Features:
    """Features for every player who took part, or is expected to."""
    box = box.with_columns(
        group=pl.col("position").replace_strict(GROUPS, default=1, return_dtype=pl.Int64)
    )
    games = team_features(box, shots, schedule).join(
        absences(box), on=["game_id", "team_id"], how="left"
    )
    games = games.with_columns(pl.col("^out_.*$").fill_null(0.0))
    rows = (
        box.filter(AVAILABLE)
        .join(_shots_by(shots, ["game_id", "player_id"]), on=["game_id", "player_id"], how="left")
        .with_columns(
            pl.col("^[ams]_.*$").fill_null(0),
            played=pl.col("minutes") > 0,
            starter=pl.col("starter").fill_null(False),
        )
        .sort("game_date", "game_id", "team_id", "player_id")
    )
    columns = _player_history(rows)
    columns |= _opponent_results(rows, columns) | _workload(rows) | _chances(rows)
    rows = rows.with_columns([pl.Series(name, value) for name, value in columns.items()])
    rows = _add_passing(_add_competition(_add_games(rows, games)))
    pairs = pl.DataFrame() if matchups is None else matchups
    rows = rows.with_columns(defender_threes=pl.Series(defender_threes(rows, pairs)))
    x = rows.select(pl.col("^x_.*$").cast(pl.Float64))
    unknown = [c.name for c in x if c.null_count() or not c.is_finite().all()]
    if unknown:
        raise ValueError(f"missing values in {len(unknown)} factors, such as {unknown[0]}")
    return Features(rows, games)


def _player_history(rows: pl.DataFrame) -> dict[str, Floats]:
    player, day, season = _ints(rows, "player_id"), _ints(rows, "game_date"), _ints(rows, "season")
    group = _ints(rows, "group")
    names = [
        "played", "minutes", "pts", "reb", "ast", "fg3m", "oreb", "fga", "fg3a", "fta", "ftm",
        "tov", "stl", "blk", "pf", "fgm",
        *[f"a_{z}" for z in ZONES], *[f"m_{z}" for z in ZONES], *[f"s_{s}" for s in STYLES],
        "plus_minus",
    ]  # fmt: skip
    values = rows.select(names).to_numpy().astype(float)
    # The minutes a player gets when starting and when not are different habits.
    started = rows["starter"].to_numpy().astype(float)
    ones = np.ones_like(started)
    values = np.column_stack([values, started, started * values[:, 1], values[:, 1] ** 2, ones])
    names += ["starts", "start_minutes", "minutes_squared", "available"]
    at = {name: i for i, name in enumerate(names)}

    league = _league(day, values, group)
    league = league / league[:, 1:2]

    out: dict[str, Floats] = {}
    sums = {
        half: past_sums(player, day, season, values, half, CARRY)
        for half in (2.0, MINUTES_HALF_LIFE, 10.0, 12.0, 20.0, 40.0, 80.0)
    }

    def rate(name: str, half: float, strength: float) -> Floats:
        table = sums[half]
        return shrink(table[:, at[name]], table[:, 1], league[:, at[name]], strength)

    for half, label in ((2.0, "now"), (MINUTES_HALF_LIFE, "recent"), (40.0, "season")):
        out[f"x_minutes_{label}"] = shrink(sums[half][:, 1], sums[half][:, 0], 18.0, 0.7)
    table = sums[12.0]
    average = shrink(table[:, 1], table[:, 0], 18.0, 0.7)
    square = shrink(table[:, at["minutes_squared"]], table[:, 0], 18.0**2 + 60, 2)
    out["x_minutes_spread"] = np.sqrt(np.maximum(square - average**2, 9))
    out["x_start_rate"] = shrink(table[:, at["starts"]], table[:, 0], 0.4, 1)
    bench_minutes = table[:, 1] - table[:, at["start_minutes"]]
    bench_games = table[:, 0] - table[:, at["starts"]]
    out["x_starter"] = started
    out["x_play_rate"] = shrink(table[:, 0], table[:, at["available"]], 0.7, 1)
    first = shrink(
        table[:, at["start_minutes"]], table[:, at["starts"]], np.maximum(average, 26), 1.5
    )
    bench = shrink(bench_minutes, bench_games, np.minimum(average, 22), 1.5)
    out["x_minutes_in_role"] = np.where(started == 1, first, bench)
    out["minutes_in_other_role"] = np.where(started == 1, bench, first)
    for stat in STATS:
        out[f"x_{stat}_rate"] = rate(stat, RATE_HALF_LIFE[stat], 150)
        out[f"x_{stat}_rate_recent"] = rate(stat, MINUTES_HALF_LIFE, 100)
    for name in ("oreb", "fga", "fg3a", "fta", "tov", "stl", "blk", "pf"):
        out[f"x_{name}_rate"] = rate(name, 20.0, 100)
    out["x_fga_rate_recent"] = rate("fga", MINUTES_HALF_LIFE, 60)
    # Form changes at different speeds for different players, so the model sees several.
    for name in (*STATS, "fga"):
        out[f"x_{name}_rate_10"] = rate(name, 10.0, 120)
        out[f"x_{name}_rate_80"] = rate(name, 80.0, 120)
    table = sums[40.0]
    # Points the team gains on its opponent per 48 minutes with him on court.
    out["x_plus_minus"] = 48 * shrink(table[:, at["plus_minus"]], table[:, 1], 0.0, 600)
    out["x_fg3_pct"] = shrink(table[:, at["fg3m"]], table[:, at["fg3a"]], 0.36, 150)
    out["x_ft_pct"] = shrink(table[:, at["ftm"]], table[:, at["fta"]], 0.78, 40)
    attempts = np.sum([table[:, at[f"a_{z}"]] for z in ZONES], axis=0)
    mix = np.sum([league[:, at[f"a_{z}"]] for z in ZONES], axis=0)
    for zone in ZONES:
        share = league[:, at[f"a_{zone}"]] / mix
        out[f"x_{zone}_share"] = shrink(table[:, at[f"a_{zone}"]], attempts, share, 40)
        pct = league[:, at[f"m_{zone}"]] / league[:, at[f"a_{zone}"]]
        out[f"x_{zone}_pct"] = shrink(table[:, at[f"m_{zone}"]], table[:, at[f"a_{zone}"]], pct, 60)
    for style in STYLES:
        share = league[:, at[f"s_{style}"]] / mix
        out[f"x_{style}_share"] = shrink(table[:, at[f"s_{style}"]], attempts, share, 40)

    out["x_games"] = past_sums(player, day, season, values[:, :1], 1e9, 0.0)[:, 0]
    out["x_games_ever"] = past_sums(player, day, season, values[:, :1], 1e9, 1.0)[:, 0]
    gaps = rows.select(
        (
            pl.col("game_date")
            - pl.when(pl.col("played")).then(pl.col("game_date"))
            .forward_fill().shift(1).over("player_id")
        )
        .dt.total_days().clip(0, 60).fill_null(60).cast(pl.Float64)
    )  # fmt: skip
    out["x_days_off"] = gaps.to_series().to_numpy()
    out["x_group"] = group.astype(float)
    return out


def _chances(rows: pl.DataFrame) -> dict[str, Floats]:
    """How much of what is there to take a player takes, and how much there usually is.

    An assist needs a teammate's basket and a rebound needs a miss, so a player's share of
    those says more about his next game than his plain rate does.
    """
    side = ["game_id", "team_id"]
    counted = ["fgm", "fga", "reb", "ast", "minutes"]
    totals = rows.group_by(side).agg(pl.col(counted).sum().cast(pl.Float64))
    pairs = rows.select(*side, "opponent_id", "game_date", "season").unique(
        side, keep="first", maintain_order=True
    )
    theirs = totals.rename({"team_id": "opponent_id"} | {c: f"opp_{c}" for c in counted})
    teams = pairs.join(totals, on=side, how="left", maintain_order="left").join(
        theirs, on=["game_id", "opponent_id"], how="left", maintain_order="left"
    )
    teams = teams.with_columns(pl.col(counted + [f"opp_{c}" for c in counted]).fill_null(0.0))
    here = rows.select(side).join(teams, on=side, how="left", maintain_order="left")

    player, day, season = _ints(rows, "player_id"), _ints(rows, "game_date"), _ints(rows, "season")
    minutes, assists, rebounds, baskets = (
        rows[name].to_numpy().astype(float) for name in ("minutes", "ast", "reb", "fgm")
    )
    on_court = 5 * minutes / np.maximum(here["minutes"].to_numpy(), 1)
    values = np.column_stack(
        [
            assists,
            np.maximum(here["fgm"].to_numpy() - baskets, 0) * on_court,
            rebounds,
            (here["reb"] + here["opp_reb"]).to_numpy() * on_court,
        ]
    )
    everyone = np.zeros_like(player)
    league = np.maximum(past_sums(everyone, day, everyone, values, 80.0, 1.0), 1e-9)
    out: dict[str, Floats] = {}
    for half in (12, 40):
        own = past_sums(player, day, season, values, float(half), CARRY)
        usual = league[:, 0] / league[:, 1], league[:, 2] / league[:, 3]
        out[f"x_ast_share_{half}"] = shrink(own[:, 0], own[:, 1], usual[0], 40)
        out[f"x_reb_share_{half}"] = shrink(own[:, 2], own[:, 3], usual[1], 150)

    recent = rows.select("player_id", "game_date", "played", *STATS).with_row_index("row")
    recent = recent.sort("player_id", "game_date").with_columns(
        [
            pl.when("played").then(pl.col(stat).cast(pl.Float64)).shift(1)
            .rolling_median(10, min_samples=1).over("player_id").alias(stat)
            for stat in ("pts", "reb", "ast")
        ]
    ).sort("row")  # fmt: skip
    for stat in ("pts", "reb", "ast"):
        out[f"x_{stat}_middle"] = recent[stat].fill_null(0.0).to_numpy()

    environment = _shooting(teams)
    here = rows.select(side).join(environment, on=side, how="left", maintain_order="left")
    return out | {name: here[name].to_numpy() for name in environment.columns if name[:2] == "x_"}


def _shooting(teams: pl.DataFrame) -> pl.DataFrame:
    """The baskets and misses to expect from both teams, from their last 20 or so games."""
    team, day, season = _ints(teams, "team_id"), _ints(teams, "game_date"), _ints(teams, "season")
    made, tried, assists, allowed, faced = (
        teams[name].to_numpy() for name in ("fgm", "fga", "ast", "opp_fgm", "opp_fga")
    )
    values = np.column_stack(
        [made, tried - made, allowed, faced - allowed, assists, np.ones_like(made)]
    )
    everyone = np.zeros_like(team)
    own = past_sums(team, day, season, values, TEAM_HALF_LIFE, CARRY)
    league = np.maximum(past_sums(everyone, day, everyone, values, 80.0, 1.0), 1e-9)

    def usual(at: int) -> Floats:
        return shrink(own[:, at], own[:, 5], league[:, at] / league[:, 5], 4)

    known = teams.select("game_id", "team_id", "opponent_id").with_columns(
        makes=usual(0), misses=usual(1), makes_against=usual(2), misses_against=usual(3),
        x_chances_assisted=shrink(own[:, 4], own[:, 0], league[:, 4] / league[:, 0], 80),
    )  # fmt: skip
    names = ["makes", "misses", "makes_against", "misses_against"]
    other = known.select(
        "game_id",
        pl.col("team_id").alias("opponent_id"),
        *[pl.col(n).alias(f"o_{n}") for n in names],
    )
    return known.join(other, on=["game_id", "opponent_id"], how="left").select(
        "game_id", "team_id", "x_chances_assisted",
        x_chances_makes=(pl.col("makes") + pl.col("o_makes_against")) / 2,
        x_chances_own_misses=(pl.col("misses") + pl.col("o_misses_against")) / 2,
        x_chances_opp_misses=(pl.col("o_misses") + pl.col("misses_against")) / 2,
    )  # fmt: skip


def _workload(rows: pl.DataFrame) -> dict[str, Floats]:
    """Minutes played over the last days, before the game's own day."""
    ordered = rows.select("player_id", "game_date", "minutes").with_row_index("row")
    ordered = ordered.sort("player_id", "game_date")
    names = {f"x_minutes_{days}_days": days for days in (4, 7, 14)}
    ordered = ordered.with_columns(
        *[
            pl.col("minutes")
            .rolling_sum_by("game_date", f"{days}d", closed="left")
            .over("player_id")
            .alias(name)
            for name, days in names.items()
        ],
        x_minutes_last_game=pl.col("minutes").shift(1).over("player_id"),
    ).sort("row")
    return {
        name: ordered[name].fill_null(0.0).to_numpy() for name in (*names, "x_minutes_last_game")
    }


def _opponent_results(rows: pl.DataFrame, known: dict[str, Floats]) -> dict[str, Floats]:
    """How players did against this opponent, compared with their own usual rates."""
    day, season, group = _ints(rows, "game_date"), _ints(rows, "season"), _ints(rows, "group")
    player, opponent, team = (
        _ints(rows, "player_id"), _ints(rows, "opponent_id"), _ints(rows, "team_id")
    )  # fmt: skip
    minutes = rows["minutes"].to_numpy()
    surprise = np.column_stack(
        [
            minutes,
            *[rows[stat].to_numpy() - known[f"x_{stat}_rate"] * minutes for stat in STATS],
        ]
    )
    against_group = past_sums(opponent * 3 + group, day, season, surprise, 20.0, CARRY)
    against_all = past_sums(opponent, day, season, surprise, 20.0, CARRY)
    head_to_head = past_sums(player * 100 + opponent, day, season, surprise, 6.0, 0.7)
    with_team = past_sums(player * 100 + team, day, season, surprise[:, :1], 1e9, 1.0)
    out = {"x_minutes_with_team": np.minimum(with_team[:, 0], 2000)}
    for i, stat in enumerate(STATS, start=1):
        out[f"x_{stat}_vs_defense"] = shrink(against_all[:, i], against_all[:, 0], 0.0, 1000)
        out[f"x_{stat}_vs_position"] = shrink(against_group[:, i], against_group[:, 0], 0.0, 1000)
        out[f"x_{stat}_vs_opponent"] = shrink(head_to_head[:, i], head_to_head[:, 0], 0.0, 200)
    return out


def _add_competition(rows: pl.DataFrame) -> pl.DataFrame:
    """How many minutes and shots tonight's available teammates usually take.

    Also what the available opponents bring: size, shot blocking, steals and fouls.
    """
    side = ["game_id", "team_id"]
    minutes = pl.col("x_minutes_in_role") * pl.col("x_play_rate")
    shots = minutes * pl.col("x_fga_rate")
    opponents = rows.group_by("game_id", opponent_id=pl.col("team_id")).agg(
        *[
            (minutes * pl.col(f"x_{name}_rate")).sum().alias(f"x_facing_{name}")
            for name in ("blk", "stl", "reb", "pf")
        ],
        x_facing_centers=minutes.filter(pl.col("group") == 2).sum(),
    )
    rows = rows.join(opponents, on=["game_id", "opponent_id"], how="left", maintain_order="left")
    # Baskets other than free throws and threes come at two points each.
    baskets = (
        minutes
        * (pl.col("x_pts_rate") - pl.col("x_fta_rate") * pl.col("x_ft_pct") - pl.col("x_fg3m_rate"))
        / 2
    )
    threes = minutes * pl.col("x_fg3a_rate")
    return rows.with_columns(
        x_crowd_makes=baskets.sum().over(side) - baskets,
        x_crowd_threes=threes.sum().over(side) - threes,
        x_crowd_minutes=minutes.sum().over(side) - minutes,
        x_crowd_position=minutes.sum().over([*side, "group"]) - minutes,
        x_crowd_shots=shots.sum().over(side) - shots,
        x_crowd_assists=(minutes * pl.col("x_ast_rate")).sum().over(side)
        - minutes * pl.col("x_ast_rate"),
        x_crowd_rebounds=(minutes * pl.col("x_reb_rate")).sum().over(side)
        - minutes * pl.col("x_reb_rate"),
        x_minutes_rank=minutes.rank("ordinal", descending=True).over(side).cast(pl.Float64),
    )


def _add_passing(rows: pl.DataFrame) -> pl.DataFrame:
    """How a player passes over a long time, and whether tonight's teammates finish passes.

    Assists need a teammate who scores off the pass. Some score mostly that way and others
    make their own shots, so an assist rate means more next to one kind than the other.
    """
    side = ["game_id", "team_id"]
    player, day, season = _ints(rows, "player_id"), _ints(rows, "game_date"), _ints(rows, "season")
    # Minutes shared with each teammate, added up, in games whose shots are on file.
    shared = pl.col("minutes") * (pl.col("minutes").sum().over(side) - pl.col("minutes")) / 48
    on_file = pl.col("s_assisted").sum().over(side) > 0
    counts = rows.select(
        assists=pl.when(on_file).then(pl.col("ast")).otherwise(0),
        assisted=pl.when(on_file).then(pl.col("s_assisted")).otherwise(0),
        shared=pl.when(on_file).then(shared).otherwise(0),
    ).to_numpy().astype(float)  # fmt: skip
    league = _league(day, counts)
    usual = shrink(league[:, 1], league[:, 2], 0.024, 1)
    passed = past_sums(player, day, season, counts, 15.0, PASSING_CARRY)
    scored = past_sums(player, day, season, counts, 25.0, PASSING_CARRY)
    finishing = shrink(scored[:, 1], scored[:, 2], usual, 300)
    passing = shrink(passed[:, 0], passed[:, 2], usual, 300)

    plain = rows.select("ast", "minutes").to_numpy().astype(float)
    season_long = past_sums(player, day, season, plain, 40.0, PASSING_CARRY)
    career = past_sums(player, day, season, plain, 200.0, 1.0)
    minutes = pl.col("x_minutes_in_role") * pl.col("x_play_rate")
    beside = minutes.sum().over(side) - minutes
    finishers = (minutes * pl.col("finishing")).sum().over(side) - minutes * pl.col("finishing")
    rows = rows.with_columns(
        x_ast_rate_40=shrink(season_long[:, 0], season_long[:, 1], USUAL_ASSISTS, 40),
        x_ast_rate_200=shrink(career[:, 0], career[:, 1], USUAL_ASSISTS, 40),
        finishing=finishing,
        passing=passing / usual,
    )
    rows = rows.with_columns(
        x_set_up=pl.when(beside > 0).then(finishers / beside).otherwise(pl.Series(usual))
    )
    return rows.with_columns(x_receivers=pl.col("x_set_up") * pl.col("passing")).drop(
        "finishing", "passing"
    )


def _add_games(rows: pl.DataFrame, games: pl.DataFrame) -> pl.DataFrame:
    details = games.drop(
        "season", "season_type", "game_date", "opponent_id", "is_home", "score", "allowed", "poss"
    )
    own = details.rename(
        {c: f"x_own_{c.removeprefix('t_')}" for c in details.columns if c[:2] in ("t_", "ou")}
    )
    opponent = details.rename(
        {c: f"x_opp_{c.removeprefix('t_')}" for c in details.columns if c[:2] in ("t_", "ou")}
        | {"team_id": "opponent_id"}
    )
    rows = rows.join(own, on=["game_id", "team_id"], how="left").join(
        opponent, on=["game_id", "opponent_id"], how="left"
    )
    # How well this defence suits the player: his shots, at the rate and success it allows.
    fit = pl.sum_horizontal(
        [
            pl.col(f"x_{z}_share") * pl.col(f"x_{z}_pct") * (3 if z == "three" else 2)
            * (pl.col(f"x_opp_allows_{z}_pct") / pl.col(f"x_opp_league_{z}_pct"))
            * (pl.col(f"x_opp_allows_{z}_share") / pl.col(f"x_opp_league_{z}_share"))
            for z in ZONES
        ]
    )  # fmt: skip
    usual = pl.sum_horizontal(
        [pl.col(f"x_{z}_share") * pl.col(f"x_{z}_pct") * (3 if z == "three" else 2) for z in ZONES]
    )
    margin = (
        pl.col("x_own_offense") - pl.col("x_own_defense")
        - pl.col("x_opp_offense") + pl.col("x_opp_defense")
    ) / 2  # fmt: skip
    return rows.with_columns(
        x_home=pl.col("is_home").cast(pl.Float64),
        x_playoffs=(pl.col("season_type") != 2).cast(pl.Float64),
        x_matchup_fit=fit / usual,
        x_strength_gap=margin,
        x_mismatch=margin.abs(),
        x_game_pace=pl.col("x_own_pace") + pl.col("x_opp_pace"),
        x_out_same_group=pl.when(pl.col("group") == 0)
        .then(pl.col("x_own_out_minutes_0"))
        .when(pl.col("group") == 1)
        .then(pl.col("x_own_out_minutes_1"))
        .otherwise(pl.col("x_own_out_minutes_2")),
    ).drop("^x_(own|opp)_league_.*$", "^x_own_allows_.*$", "x_opp_hour", "x_opp_national_tv")
