import polars as pl
import pytest
from test_model import league

from nba_picks.stats import early, quality

MINUTES = {slot: 34.0 if slot <= 5 else 70 / 3 for slot in range(1, 9)}


@pytest.fixture(scope="module")
def season():
    """The made-up season before and during its last day of three games."""
    box, _, schedule = league()
    last = schedule["game_date"].max()
    today = pl.col("game_date") == last
    waiting = schedule.with_columns(completed=~today)
    return box.filter(~today), box.filter(today), waiting


def payload(rows, status="final"):
    """What the price feed says about a finished game, with its own short names for teams."""
    first = rows.filter(pl.col("is_home")).row(0, named=True)
    return {"status": status, "home_score": first["team_score"],
            "away_score": first["opponent_score"], "stats": [
        {"player_name": row["player_name"], "team_abbr": f"X{row['team_id']}",
         "stat_type": theirs, "stat_value": value}
        for row in rows.iter_rows(named=True)
        for theirs, value in [("minutes", MINUTES[row["player_id"] % 10])]
        + [(theirs, float(row[ours])) for theirs, ours in early.COUNTS.items()]
    ]}  # fmt: skip


def games(season):
    past, night, schedule = season
    for (game,), rows in night.group_by("game_id", maintain_order=True):
        yield schedule.filter(pl.col("game_id") == game).row(0, named=True), rows


def test_an_early_game_is_the_box_score_of_the_morning(season):
    past = season[0]
    for game, rows in games(season):
        starters = {f"player {player}" for player in rows.filter(pl.col("starter"))["player_id"]}
        built = early.build(payload(rows), game, past, starters, set())
        same = [name for name in rows.columns if name not in ("minutes", "plus_minus")]
        assert built.schema == past.schema
        assert (
            built.select(same)
            .sort("player_id")
            .equals(rows.select(same).cast(built.select(same).schema).sort("player_id"))
        )
        on_court = built.group_by("is_home").agg(pl.col("plus_minus").sum() / 5).sort("is_home")
        margin = game_margin(rows)
        assert on_court["plus_minus"].to_list() == pytest.approx([-margin, margin])


def game_margin(rows):
    home = rows.filter(pl.col("is_home")).row(0, named=True)
    return home["team_score"] - home["opponent_score"]


def test_what_does_not_add_up_waits_for_the_morning(season):
    game, rows = next(games(season))
    full, past = payload(rows), season[0]
    assert early.build(payload(rows, "in_progress"), game, past, set(), set()) is None
    short = full | {"stats": full["stats"][len(early.COUNTS) + 1 :]}  # one player is missing
    assert early.build(short, game, past, set(), set()) is None


def test_newcomers_and_those_who_stayed_on_the_bench(season):
    game, rows = next(games(season))
    past = season[0].filter(pl.col("player_id") != rows["player_id"][0])
    bench = {past.filter(pl.col("team_id") == game["home_id"])["player_name"][0].lower()}
    without = rows.filter(pl.col("player_name").str.to_lowercase().is_in(bench).not_())
    built = early.build(payload(rows), game, past, set(), {"nobody we know"})
    assert built.filter(pl.col("player_id") < 0).height == 1
    assert built.group_by("team_id").agg(pl.col("starter").sum())["starter"].to_list() == [5, 5]
    assert without.height == rows.height - 1
    extra = early.build(payload(rows), game, season[0], set(), bench)
    assert extra.height == rows.height  # he played, so he is not listed twice


def test_a_night_counts_once_every_game_is_in(season, tmp_path):
    past, _, schedule = season
    last = schedule["game_date"].max()
    for number, (game, rows) in enumerate(games(season)):
        assert early.nights(tmp_path, schedule) == []
        assert early.add(tmp_path, past, schedule)[0].height == past.height, number
        early.save(tmp_path, game["game_id"], early.build(payload(rows), game, past, set(), set()))
        assert early.known(tmp_path, game["game_id"])
    assert early.nights(tmp_path, schedule) == [last]
    box, done = early.add(tmp_path, past, schedule)
    assert box["game_date"].max() == last and done["completed"].all()
    tomorrow = done["game_date"].max().replace(year=2027)
    assert quality.stale_days(done, tomorrow) == 0 < quality.stale_days(schedule, tomorrow)
    # The full files arrive.
    early.tidy(tmp_path, done)
    assert early.nights(tmp_path, schedule) == []
    assert early.add(tmp_path, past, schedule)[0].height == past.height
