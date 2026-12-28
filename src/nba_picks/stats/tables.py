"""Turn raw hoopR files into the small, clean tables the model uses."""

from pathlib import Path

import polars as pl

from nba_picks.files import replacing
from nba_picks.stats.hoopr import raw_path

# ESPN season types: 2 regular season, 3 playoffs, 5 play-in.
COMPETITIVE = [2, 3, 5]
# The 30 franchises use ESPN team ids 1-30; All-Star teams use others.
NBA_TEAM = pl.col("team_id").is_between(1, 30)
# Channels shown across the United States. NBA TV mostly shares local broadcasts.
NATIONAL_TV = "ABC|ESPN|TNT|NBC|Prime|Peacock"


def team_adds_up(pts: pl.Expr, minutes: pl.Expr, team_score: pl.Expr) -> pl.Expr:
    """Whether a team's player rows account for its points and its minutes.

    Rounded minutes add up to about 240, plus 25 for each overtime.
    """
    team_game = ["game_id", "team_id"]
    points_match = pts.sum().over(team_game) == team_score
    minutes_match = ((minutes.sum().over(team_game) - 240) % 25).is_between(6, 19).not_()
    return points_match & minutes_match


def build_player_games(raw: pl.LazyFrame) -> pl.DataFrame:
    """One row per listed player per game.

    `complete` is false for every player of a team whose rows do not add up to
    its score or playing time: the source sometimes leaves a player out.
    """
    counts = {
        "field_goals_made": "fgm",
        "field_goals_attempted": "fga",
        "three_point_field_goals_made": "fg3m",
        "three_point_field_goals_attempted": "fg3a",
        "free_throws_made": "ftm",
        "free_throws_attempted": "fta",
        "offensive_rebounds": "oreb",
        "defensive_rebounds": "dreb",
        "rebounds": "reb",
        "assists": "ast",
        "steals": "stl",
        "blocks": "blk",
        "turnovers": "tov",
        "fouls": "pf",
        "points": "pts",
    }
    return (
        raw.filter(pl.col("season_type").is_in(COMPETITIVE) & NBA_TEAM)
        .select(
            pl.col("game_id").cast(pl.Int64),
            pl.col("season").cast(pl.Int32),
            pl.col("season_type").cast(pl.Int8),
            pl.col("game_date").cast(pl.Date),
            pl.col("athlete_id").cast(pl.Int64).alias("player_id"),
            pl.col("athlete_display_name").alias("player_name"),
            pl.col("athlete_position_abbreviation").alias("position"),
            pl.col("team_id").cast(pl.Int64),
            pl.col("team_abbreviation").alias("team"),
            pl.col("opponent_team_id").cast(pl.Int64).alias("opponent_id"),
            pl.col("opponent_team_abbreviation").alias("opponent"),
            (pl.col("home_away") == "home").alias("is_home"),
            pl.col("starter").cast(pl.Boolean),
            pl.col("did_not_play").cast(pl.Boolean),
            pl.col("reason"),
            pl.col("minutes").cast(pl.Float64).fill_null(0.0),
            *[
                pl.col(source).cast(pl.Int32).fill_null(0).alias(name)
                for source, name in counts.items()
            ],
            # Points by which the team outscored its opponent with the player on court.
            pl.col("plus_minus")
            .cast(pl.String)
            .str.strip_prefix("+")
            .cast(pl.Float64, strict=False)
            .fill_null(0.0),
            pl.col("team_score").cast(pl.Int32),
            pl.col("opponent_team_score").cast(pl.Int32).alias("opponent_score"),
        )
        .with_columns(complete=team_adds_up(pl.col("pts"), pl.col("minutes"), pl.col("team_score")))
        .sort("game_date", "game_id", "team_id", "player_id")
        .collect()
    )


def is_three() -> pl.Expr:
    """Whether a shot was a three.

    Files before 2024-25 do not say so directly. Made shots show it in their value and
    most misses in their text. The rest are placed on the court: x is measured from
    midcourt, y from the middle, and the line is 23.75 feet out, or 22 in the corners.
    Checked against box scores, this gives the exact count for over 99% of player games.
    """
    text = pl.col("text").fill_null("")
    distance = pl.col("shot_distance").cast(pl.Float64)
    corner = (pl.col("coordinate_y").cast(pl.Float64).abs() >= 21.5) & (
        pl.col("coordinate_x").cast(pl.Float64).abs() >= 33
    )
    return (
        pl.when(pl.col("points_attempted").is_not_null())
        .then(pl.col("points_attempted").cast(pl.Int32) == 3)
        .when(pl.col("is_made_shot").cast(pl.Boolean))
        .then(pl.col("score_value").cast(pl.Int32) == 3)
        .when(text.str.contains("(?i)three point"))
        .then(pl.lit(True))
        .when(text.str.contains("(?i)two point"))
        .then(pl.lit(False))
        .otherwise((distance >= 23.5) | corner)
    )


def build_shots(raw: pl.LazyFrame) -> pl.DataFrame:
    """One row per field goal attempt, with the team defending it."""
    distance = pl.col("shot_distance").cast(pl.Float64)
    zone = (
        pl.when(is_three())
        .then(pl.lit("three"))
        .when(distance <= 4)
        .then(pl.lit("rim"))
        .when(distance <= 14)
        .then(pl.lit("paint_short"))
        .when(distance.is_not_null())
        .then(pl.lit("mid"))
    )
    return (
        raw.filter(
            pl.col("season_type").is_in(COMPETITIVE)
            & pl.col("is_field_goal").cast(pl.Boolean)
            & NBA_TEAM
        )
        .select(
            pl.col("game_id").cast(pl.Int64),
            pl.col("season").cast(pl.Int32),
            pl.col("game_date").cast(pl.Date),
            pl.col("shooter_player_id").cast(pl.Int64).alias("player_id"),
            pl.col("team_id").cast(pl.Int64),
            pl.when(pl.col("team_id") == pl.col("home_team_id"))
            .then(pl.col("away_team_id"))
            .otherwise(pl.col("home_team_id"))
            .cast(pl.Int64)
            .alias("defense_id"),
            pl.col("period").cast(pl.Int8),
            distance.alias("distance"),
            zone.alias("zone"),
            is_three().alias("is_three"),
            pl.col("is_made_shot").cast(pl.Boolean).alias("made"),
            pl.col("is_assisted").cast(pl.Boolean).alias("assisted"),
            pl.col("assist_player_id").cast(pl.Int64),
            pl.col("shot_family"),
            pl.col("is_driving").cast(pl.Boolean).alias("driving"),
            pl.col("is_pullup").cast(pl.Boolean).alias("pullup"),
            pl.col("is_transition").cast(pl.Boolean).alias("transition"),
            pl.col("is_garbage_time").cast(pl.Boolean).alias("garbage_time"),
            pl.col("is_end_period_heave").cast(pl.Boolean).alias("heave"),
        )
        .sort("game_date", "game_id")
        .collect()
    )


def build_schedule(raw: pl.LazyFrame) -> pl.DataFrame:
    return (
        raw.filter(
            pl.col("season_type").cast(pl.Int32).is_in(COMPETITIVE)
            & pl.col("home_id").cast(pl.Int64).is_between(1, 30)
            & pl.col("away_id").cast(pl.Int64).is_between(1, 30)
        )
        .select(
            pl.col("game_id").cast(pl.Int64),
            pl.col("season").cast(pl.Int32),
            pl.col("season_type").cast(pl.Int8),
            pl.col("game_date").cast(pl.Date),
            pl.col("home_id").cast(pl.Int64),
            pl.col("away_id").cast(pl.Int64),
            pl.col("home_display_name").alias("home_name"),
            pl.col("away_display_name").alias("away_name"),
            pl.col("neutral_site").cast(pl.Boolean),
            (pl.col("game_date_time").dt.hour() + pl.col("game_date_time").dt.minute() / 60).alias(
                "tip_hour"
            ),
            pl.col("broadcast").str.contains(NATIONAL_TV).fill_null(False).alias("national_tv"),
            pl.col("status_type_completed").cast(pl.Boolean).alias("completed"),
        )
        .unique("game_id", keep="last")
        .sort("game_date", "game_id")
        .collect()
    )


BUILDERS = {
    "player_games": ("player_box", build_player_games),
    "shots": ("play_by_play", build_shots),
    "schedule": ("schedule", build_schedule),
}


def table_path(data_dir: Path, table: str, season: int) -> Path:
    return data_dir / "tables" / table / f"{season}.parquet"


def build_season(data_dir: Path, season: int) -> dict[str, pl.DataFrame]:
    tables = {}
    for table, (dataset, builder) in BUILDERS.items():
        tables[table] = builder(pl.scan_parquet(raw_path(data_dir, dataset, season)))
    return tables


def save_season(data_dir: Path, season: int, tables: dict[str, pl.DataFrame]) -> None:
    for table, frame in tables.items():
        with replacing(table_path(data_dir, table, season)) as draft:
            frame.write_parquet(draft)


def load(data_dir: Path, table: str, seasons: list[int]) -> pl.DataFrame:
    return pl.concat([pl.read_parquet(table_path(data_dir, table, s)) for s in seasons])


def load_box(data_dir: Path, seasons: list[int]) -> pl.DataFrame:
    """Player games the model may use: both teams' rows must add up.

    With one side missing, the opponent and the pace of the game are unknown.
    """
    box = load(data_dir, "player_games", seasons)
    return box.filter(pl.col("complete").all().over("game_id"))
