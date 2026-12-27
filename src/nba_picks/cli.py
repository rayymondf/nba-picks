"""Command line: `uv run nba-picks --help`."""

import logging
import time
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl
import typer

from nba_picks import daily
from nba_picks.config import Settings
from nba_picks.model import evaluate
from nba_picks.odds import collect, price_check
from nba_picks.odds.propline import PropLine
from nba_picks.stats.refresh import refresh_stats
from nba_picks.storage import database

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """NBA betting pick analysis."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx logs full URLs, and one feed takes its API key in the URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command()
def stats(rebuild: bool = typer.Option(False, help="Rebuild every season's tables.")) -> None:
    """Download new games, rebuild the tables and check them."""
    failed = False
    for season, checks in refresh_stats(Settings(), all_seasons=rebuild).items():
        typer.echo(f"{season - 1}-{season % 100:02d}")
        for check in checks:
            failed |= not check.passed
            typer.echo(f"  {'ok  ' if check.passed else 'FAIL'} {check.name}: {check.detail}")
    if failed:
        raise typer.Exit(1)


@app.command()
def predict(day: str = typer.Option("", help="A date such as 2026-12-27. Default: today.")) -> None:
    """Show what the model expects from a day's games."""
    chosen = date.fromisoformat(day) if day else daily.today()
    try:
        result = daily.make_forecast(Settings(), chosen)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    names = dict(result.players.select("team_id", "team").unique().iter_rows())
    margins = result.models.margin.predict(result.games)
    totals = result.models.total.predict(result.games)
    for game, margin, total in zip(
        result.games.iter_rows(named=True), margins, totals, strict=True
    ):
        home, away = names[game["team_id"]], names[game["opponent_id"]]
        chance = result.home_wins_by_more_than(game["game_id"], 0)
        typer.echo(f"\n{away} at {home}: {home} {chance:.0%}, by {margin:+.1f}, total {total:.0f}")
        top = result.players.filter(pl.col("game_id") == game["game_id"]).sort(
            "expected_pts", descending=True
        )
        for row in top.head(6).iter_rows(named=True):
            typer.echo(
                f"  {row['player_name']:<26}{row['team']:<5}"
                f"{row['expected_minutes']:>5.1f} min {row['expected_pts']:>5.1f} pts "
                f"{row['expected_reb']:>5.1f} reb {row['expected_ast']:>5.1f} ast "
                f"{row['expected_fg3m']:>4.1f} threes"
            )


@app.command()
def test_model(seasons: list[int]) -> None:
    """Predict past seasons month by month from earlier games only, and score the result."""
    settings = Settings()
    result = evaluate.test_seasons(settings.data_dir, settings.first_season, seasons)
    with pl.Config(tbl_rows=-1, tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True):
        typer.echo(result.summary())
        typer.echo(result.calibration())


@app.command()
def init_db() -> None:
    """Create the database tables. Safe to run again."""
    with database.connect(Settings().database_url.get_secret_value()) as connection:
        database.create_schema(connection)
    typer.echo("Database ready.")


@app.command()
def poll() -> None:
    """Collect odds, injuries and lineups once."""
    settings = Settings()
    if settings.propline_api_key is None:
        typer.echo("Add your PropLine key to .env as PROPLINE_API_KEY first.", err=True)
        raise typer.Exit(1)
    feed = PropLine(settings.propline_api_key.get_secret_value())
    with database.connect(settings.database_url.get_secret_value()) as connection:
        odds = collect.collect_odds(connection, feed, settings.data_dir)
        injuries = collect.collect_injuries(connection, feed)
        lineups = collect.collect_lineups(connection, feed)
    typer.echo(f"{odds} prices, {injuries} injuries, {lineups} lineup spots")
    if not odds or not injuries:
        raise typer.Exit(1)


@app.command()
def run() -> None:
    """Collect on a timetable until stopped with Ctrl+C."""
    from nba_picks.schedule import build

    scheduler = build(Settings())
    scheduler.start()
    typer.echo("Collecting. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        typer.echo("Stopping.")
    finally:
        scheduler.shutdown(wait=False)


@app.command()
def price_sheet(folder: Path = Path("price-checks")) -> None:
    """Write a list of bets to look up in your betting apps."""
    now = datetime.now(UTC)
    path = folder / f"{now.astimezone():%Y-%m-%d-%H%M}.csv"
    with database.connect(Settings().database_url.get_secret_value()) as connection:
        count = price_check.write_sheet(connection, path, now)
    if not count:
        typer.echo("No fresh prices. Run `nba-picks poll` on a day with games first.", err=True)
        raise typer.Exit(1)
    typer.echo(f"Wrote {count} bets to {path}. Fill in app_line and app_price right away.")


@app.command()
def price_score(folder: Path = Path("price-checks")) -> None:
    """Compare all the prices you typed in with the feed's."""
    try:
        results = price_check.score_sheets(sorted(folder.glob("*.csv")))
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    for result in results:
        typer.echo(
            f"{result.verdict:<9} {result.book}: {result.compared} checked, {result.blank} blank, "
            f"{result.same_line} on the same line, {result.same_price} at the same price, "
            f"average payout gap {result.average_gap:.1f}%"
        )


if __name__ == "__main__":
    app()
