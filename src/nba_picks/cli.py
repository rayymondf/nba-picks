"""Command line: `uv run nba-picks --help`."""

import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import typer

from nba_picks.config import Settings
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
