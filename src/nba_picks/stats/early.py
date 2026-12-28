"""Last night's games, minutes after the last one ends.

The full files are published around 7:30 AM. PropLine has every player's numbers of a finished
game right away, all but where he shot from and his plus-minus. Such a game is kept in a file
of its own and used until the full files have it. A day is only used once all its games are in,
so that nobody is judged on half a night.
"""

from datetime import date
from pathlib import Path
from typing import Any

import polars as pl

from nba_picks.files import replacing
from nba_picks.stats.names import plain_name

COUNTS = {
    "points": "pts",
    "rebounds": "reb",
    "offensive_rebounds": "oreb",
    "defensive_rebounds": "dreb",
    "assists": "ast",
    "threes": "fg3m",
    "threes_attempted": "fg3a",
    "field_goals_made": "fgm",
    "field_goals_attempted": "fga",
    "free_throws_made": "ftm",
    "free_throws_attempted": "fta",
    "steals": "stl",
    "blocks": "blk",
    "turnovers": "tov",
    "personal_fouls": "pf",
}


def folder(data_dir: Path) -> Path:
    return data_dir / "tables" / "early"


def known(data_dir: Path, game: int) -> bool:
    return (folder(data_dir) / f"{game}.parquet").exists()


def save(data_dir: Path, game: int, rows: pl.DataFrame) -> None:
    with replacing(folder(data_dir) / f"{game}.parquet") as draft:
        rows.write_parquet(draft)


def build(
    payload: Any,
    game: dict[str, Any],
    box: pl.DataFrame,
    starters: set[str],
    waiting: set[str],
) -> pl.DataFrame | None:
    """The finished game in the shape of our box scores, or nothing if it does not add up.

    `game` is its row of the schedule and `box` the season so far, which knows the players.
    `starters` and those `waiting` on the bench go by plain name.
    """
    teams: dict[str, dict[str, dict[str, float]]] = {}
    names: dict[str, str] = {}
    for row in payload["stats"]:
        name, kind, value = row["player_name"], row["stat_type"], row["stat_value"]
        if name and value is not None and (kind in COUNTS or kind == "minutes"):
            names[plain_name(name)] = name
            people = teams.setdefault(row["team_abbr"], {})
            people.setdefault(plain_name(name), {})[kind] = float(value)
    scores = {True: payload["home_score"], False: payload["away_score"]}
    # The feed has its own short names for teams, so the points say who is who.
    sides = {
        home: people
        for people in teams.values()
        for home, score in scores.items()
        if sum(person.get("points", 0) for person in people.values()) == score
    }
    if payload["status"] != "final" or len(teams) != 2 or len(sides) != 2:
        return None

    last = box.sort("game_date").unique("player_id", keep="last")
    last = last.with_columns(
        plain=pl.col("player_name").map_elements(plain_name, return_dtype=pl.String)
    )
    seen = {(row["team_id"], row["plain"]): row for row in last.iter_rows(named=True)}
    anywhere = {row["plain"]: row for row in last.iter_rows(named=True)}
    short = dict(last.select("team_id", "team").iter_rows())
    rows: list[dict[str, Any]] = []
    for home, people in sides.items():
        team, other = game["home_id"], game["away_id"]
        if not home:
            team, other = other, team
        if any(len(person) != len(COUNTS) + 1 for person in people.values()):
            return None
        length = sum(person["minutes"] for person in people.values())
        # Five players for 48 minutes, and 25 minutes more for each overtime.
        if length < 235 or 5 < (length - 240) % 25 < 20:
            return None
        five = sorted(people, key=lambda name: (name not in starters, -people[name]["minutes"]))[:5]
        bench = [name for name in waiting if (team, name) in seen and name not in people]
        for name in [*people, *bench]:
            person = people.get(name, {})
            who = seen.get((team, name)) or anywhere.get(name) or {}
            minutes = person.get("minutes", 0.0)
            rows.append(
                {
                    "game_id": game["game_id"],
                    "season": game["season"],
                    "season_type": game["season_type"],
                    "game_date": game["game_date"],
                    # A newcomer gets a number of his own until the full files name him.
                    "player_id": who.get("player_id", -100 * game["game_id"] - len(rows)),
                    "player_name": who.get("player_name", names.get(name, name)),
                    "position": who.get("position"),
                    "team_id": team,
                    "team": short.get(team),
                    "opponent_id": other,
                    "opponent": short.get(other),
                    "is_home": home,
                    "starter": name in five,
                    "did_not_play": name not in people,
                    "reason": "COACH'S DECISION",
                    "minutes": float(round(minutes)),
                    # What he gets if the team was as good with him as without him.
                    "plus_minus": (scores[home] - scores[not home]) * 5 * minutes / length,
                    "team_score": scores[home],
                    "opponent_score": scores[not home],
                    "complete": True,
                }
                | {ours: int(person.get(theirs, 0)) for theirs, ours in COUNTS.items()}
            )
    return pl.DataFrame(rows, schema=box.schema)


def nights(data_dir: Path, schedule: pl.DataFrame) -> list[date]:
    """Days that are only complete with the early games."""
    here = [int(file.stem) for file in folder(data_dir).glob("*.parquet")]
    if not here:
        return []
    early = pl.col("game_id").is_in(here) & ~pl.col("completed")
    days = schedule.group_by("game_date").agg(
        whole=(early | pl.col("completed")).all(), used=early.any()
    )
    return sorted(days.filter(pl.col("whole") & pl.col("used"))["game_date"].to_list())


def add(
    data_dir: Path, box: pl.DataFrame, schedule: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The same tables with those days in them."""
    days = nights(data_dir, schedule)
    fresh = schedule.filter(pl.col("game_date").is_in(days) & ~pl.col("completed"))
    files = [folder(data_dir) / f"{game}.parquet" for game in fresh["game_id"]]
    if not files:
        return box, schedule
    rows = pl.read_parquet(files).select(box.columns)
    done = pl.col("completed") | pl.col("game_id").is_in(fresh["game_id"].to_list())
    return pl.concat([box, rows]), schedule.with_columns(completed=done)


def tidy(data_dir: Path, schedule: pl.DataFrame) -> None:
    """Remove the games that the full files have by now."""
    done = set(schedule.filter(pl.col("completed"))["game_id"].to_list())
    for file in folder(data_dir).glob("*.parquet"):
        if int(file.stem) in done:
            file.unlink()
