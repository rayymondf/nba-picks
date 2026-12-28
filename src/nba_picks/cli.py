"""Command line: `uv run nba-picks --help`."""

import logging
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import polars as pl
import typer

from nba_picks import collect, daily
from nba_picks.config import Settings
from nba_picks.model import evaluate, improve
from nba_picks.odds.models import Market, Side
from nba_picks.odds.pricing import decimal_to_american, read_price
from nba_picks.odds.propline import PropLine
from nba_picks.rating.board import read_board
from nba_picks.rating.judge import Bet
from nba_picks.rating.picks import Pick, rate_board, rate_own, top_parlays, top_picks
from nba_picks.rating.score import Rating
from nba_picks.stats.hoopr import current_season
from nba_picks.stats.names import plain_name
from nba_picks.stats.refresh import refresh_stats
from nba_picks.storage import database
from nba_picks.tracking import price_check
from nba_picks.tracking.record import report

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


def _return(rating: Rating) -> str:
    return "unknown" if rating.realistic is None else f"{rating.realistic:+.1%}"


def _show(pick: Pick) -> None:
    rating, offer = pick.rating, pick.offer
    typer.echo(
        f"\n{rating.grade} {rating.score:>3}  {pick.label} at {offer.price:.2f} "
        f"({decimal_to_american(offer.price):+d}) on {offer.book}"
    )
    typer.echo(
        f"        chance {rating.chance:.0%}, ours alone {pick.judgment.chance:.0%}, "
        f"expects {pick.judgment.expected:.1f}, return {_return(rating)} per dollar, "
        f"stake {rating.stake:.2%} of bankroll"
    )
    if offer.others_chance is not None:
        typer.echo(f"        {offer.others} other sportsbooks say {offer.others_chance:.0%}")
    reasons = [f"{f.name} {100 * f.effect:+.0f}" for f in pick.judgment.factors[:4]]
    typer.echo(f"        {', '.join(reasons)} (points of chance)")
    for problem in rating.broken:
        typer.echo(f"        not recommended: {problem}")


@app.command()
def picks(
    book: list[str] = typer.Option([], help="Only these sportsbooks, such as fanduel."),
    day: str = typer.Option("", help="A date such as 2026-12-27. Default: today."),
    count: int = 10,
) -> None:
    """Show the day's top picks and parlays for each sportsbook."""
    settings = Settings()
    chosen = date.fromisoformat(day) if day else daily.today()
    forecast = daily.make_forecast(settings, chosen)
    with database.opened(settings.database) as connection:
        board = read_board(connection, forecast, datetime.now(UTC))
    for name, rated in rate_board(forecast, board).items():
        if book and name not in book:
            continue
        best = top_picks(rated, count)
        typer.echo(f"\n=== {name}: {len(rated)} bets rated, {len(best)} recommended ===")
        for pick in best or rated[:3]:
            _show(pick)
        for parlay in top_parlays(best):
            legs = " + ".join(pick.label for pick in parlay.legs)
            typer.echo(f"\nparlay {parlay.rating.grade} {parlay.rating.score}: {legs}")
            typer.echo(f"        return {_return(parlay.rating)} per dollar")
    if board.unmatched:
        typer.echo(f"\nNot matched, so not rated: {', '.join(sorted(board.unmatched))}")


@app.command(name="rate")
def rate_bet(
    player: str,
    side: Side,
    line: float,
    stat: str = typer.Argument(help="Such as points, rebounds, threes, steals or double_double."),
    book: str = typer.Option(help="The sportsbook, such as bet365."),
    price: str = typer.Option("", help="The price you see, such as 1.91 or -110."),
    day: str = typer.Option("", help="A date such as 2026-12-27. Default: today."),
) -> None:
    """Rate a player bet of your own at one sportsbook."""
    settings = Settings()
    try:
        forecast = daily.make_forecast(settings, date.fromisoformat(day) if day else daily.today())
        row = forecast.players.filter(pl.col("plain") == plain_name(player))
        if row.is_empty():
            raise ValueError(f"{player} is ruled out, or not playing that day")
        bet = Bet(
            row.item(0, "game_id"), Market(f"player_{stat}"), side, line, row.item(0, "player_id")
        )
        with database.opened(settings.database) as connection:
            board = read_board(connection, forecast, datetime.now(UTC))
        _show(rate_own(forecast, board, bet, book, read_price(price) if price else None))
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None


@app.command()
def test_model(seasons: list[int]) -> None:
    """Predict past seasons month by month from earlier games only, and score the result."""
    settings = Settings()
    result = evaluate.test_seasons(settings.data_dir, settings.first_season, seasons)
    with pl.Config(tbl_rows=-1, tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True):
        typer.echo(result.summary())
        typer.echo(result.calibration())


@app.command()
def train(
    hours: float = typer.Option(1.0, help="How long to keep trying."),
    workers: int = typer.Option(0, help="Processor cores to use. Default: about half."),
) -> None:
    """Try changed versions of the model and keep one that is proven better."""
    settings, day = Settings(), daily.today()
    cores = workers or min(4, max(1, (os.cpu_count() or 2) // 2))
    results = improve.train_until(
        settings.data_dir, settings.first_season, current_season(day), day,
        datetime.now(UTC) + timedelta(hours=hours), cores,
    )  # fmt: skip
    for result in results:
        typer.echo(f"{result['title']}: {result['tested']} versions tested, {result['name']}")


@app.command()
def poll() -> None:
    """Collect odds, injuries and lineups once."""
    settings = Settings()
    if settings.propline_api_key is None:
        typer.echo("Add your PropLine key to .env as PROPLINE_API_KEY first.", err=True)
        raise typer.Exit(1)
    feed = PropLine(settings.propline_api_key.get_secret_value())
    with database.opened(settings.database) as connection:
        odds = collect.collect_odds(connection, feed, settings.data_dir)
        injuries = collect.collect_injuries(connection, feed)
        lineups = collect.collect_lineups(connection, feed)
    typer.echo(f"{odds} prices, {injuries} injuries, {lineups} lineup spots")
    if not odds or not injuries:
        raise typer.Exit(1)


@app.command()
def start(
    port: int = 8321,
    browser: bool = typer.Option(True, help="Open the app in your browser."),
    phone: bool = typer.Option(False, help="Let your phone open it over home Wi-Fi."),
) -> None:
    """Run the app: collect all day, rate bets, and serve the screens. Ctrl+C stops it."""
    from nba_picks.service.control import CHANGED
    from nba_picks.service.run import serve

    try:
        changed = serve(Settings(), port, browser, phone)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    if changed:
        raise typer.Exit(CHANGED)


@app.command()
def track_record() -> None:
    """Show how the logged picks have done. No money is involved."""
    with database.opened(Settings().database) as connection:
        for name, record in report(connection).items():
            typer.echo(f"\n{name}: {record.picks} logged, {record.waiting} waiting")
            typer.echo(
                f"  won {record.won} of {record.settled}, the model expected "
                f"{record.expected_wins:.1f}; {record.profit:+.1f} units at one unit a bet"
            )
            if record.closing_value is not None:
                typer.echo(f"  value at the closing price: {record.closing_value:+.1%}")
            typer.echo(f"  {record.verdict}")


@app.command()
def price_sheet(folder: Path = Path("price-checks")) -> None:
    """Write a list of bets to look up in your betting apps."""
    now = datetime.now(UTC)
    path = folder / f"{now.astimezone():%Y-%m-%d-%H%M}.csv"
    with database.opened(Settings().database) as connection:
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
