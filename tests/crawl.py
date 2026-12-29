"""Use every screen like an impatient person would, and report whatever looks wrong.

    uv run --group crawl python tests/crawl.py

It starts the app with a made-up league, so it never touches real picks, and drives the Chrome or
Edge already on the computer. It presses everything on every screen, types nonsense into every
field, wanders around at random, and checks after each step that:

- nothing failed in the browser or the service, and no "undefined" or "NaN" reached the screen;
- nothing sticks out sideways, and everything that can be pressed has a name and enough room;
- the screen agrees with itself: bets obey the filters, parlays use only the bets shown, and so on.

It also sends the service bets that make no sense, eight at a time.
"""

import argparse
import json
import logging
import random
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import httpx
import polars as pl
import uvicorn
from playwright.sync_api import ConsoleMessage, Error, Locator, Page, sync_playwright
from test_database import quote
from test_model import DAYS, START, league, save

from nba_picks.config import Settings
from nba_picks.model import tonight
from nba_picks.odds.models import GAME_MARKETS, TEAM_TOTALS, YES_OR_NO, Market, Side
from nba_picks.rating.board import read_board, read_next
from nba_picks.rating.both import find_other_side, find_pairs, turn_bonus_into_cash
from nba_picks.rating.judge import STAT_OF, Bet, judge
from nba_picks.rating.picks import rate_board
from nba_picks.service import api
from nba_picks.service.api import NAMES, TYPED_ONLY
from nba_picks.service.explore import Jobs
from nba_picks.service.live import Live, Snapshot
from nba_picks.service.scoreboard import FEED, Card
from nba_picks.storage import database
from nba_picks.tracking.forecasts import grade_forecasts, log_forecasts
from nba_picks.tracking.grade import grade
from nba_picks.tracking.log import found, log_picks
from nba_picks.tracking.pairs import grade_pairs, save_pairs

DAY = START + timedelta(days=2 * DAYS)
NOW = datetime(DAY.year, DAY.month, DAY.day, 20, tzinfo=UTC)
SCREENS = ["picks", "both", "games", "build", "placed", "results", "model"]
SIZES = {"phone": (360, 740), "tablet": (900, 1100), "computer": (1500, 950)}
WINNERS = {Market.MONEYLINE, Market.SPREAD}
PAGES = ["status", "both", "both?bonus=true&at=fanduel", "pairs?books=fanduel,bet99",
         f"pairs/day?day={DAY}&books=fanduel", "results", "record", "rules", "model", "days",
         "day?day=x", f"day?day={DAY}"]  # fmt: skip
ODD_INPUTS = ["", "abc", "0", "1", "-110", "+250", "1.91", "-5", "1e99", "9999999", "<b>x</b>", "é"]
# Names as long and as awkward as the league's real ones.
PEOPLE = ["Shai Gilgeous-Alexander", "Luka Dončić", "De'Aaron Fox", "Kentavious Caldwell-Pope",
          "Nickeil Alexander-Walker", "Robert Williams III", "Karl-Anthony Towns"]  # fmt: skip
TEAMS = ["Oklahoma City Thunder", "Portland Trail Blazers", "Minnesota Timberwolves",
         "LA Clippers", "Philadelphia 76ers", "Golden State Warriors"]  # fmt: skip


def made_up_app(folder: Path) -> Live:
    """A full evening: every kind of bet at every sportsbook, and some finished picks."""
    box, shots, schedule = league()
    people = {f"Player {10 + at}": name for at, name in enumerate(PEOPLE, start=1)}
    teams = {f"City T{at}": name for at, name in enumerate(TEAMS, start=1)}
    box = box.with_columns(pl.col("player_name").replace(people))
    schedule = schedule.with_columns(pl.col("home_name", "away_name").replace(teams))
    save(folder, (box, shots, schedule), DAY)
    news = tonight.News(known=True, uncertain=frozenset({"luka doncic"}))
    forecast = tonight.forecast(folder, [2026], DAY, news)
    settings = Settings(data_dir=folder, _env_file=None)  # type: ignore[call-arg]
    with database.opened(settings.database) as connection:
        quotes = list(prices(forecast))
        # The same prices for the day after, for some of the games.
        tomorrow = [
            each.model_copy(
                update={"event_id": f"{each.event_id}9",
                        "commence_time": each.commence_time + timedelta(days=1)}
            )
            for each in quotes[: len(quotes) // 2]
        ]  # fmt: skip
        database.save_poll(connection, database.Poll(quotes=quotes + tomorrow), NOW)
        board = read_board(connection, forecast, NOW)
        rated = rate_board(forecast, board)
        every = [pick for picks in rated.values() for pick in picks]
        log_picks(connection, DAY.isoformat(), board, every, NOW)
        log_forecasts(connection, DAY.isoformat(), board, every, NOW)
        since = found(connection, DAY.isoformat())
        later = read_next(
            connection, DAY + timedelta(days=1), forecast.schedule,
            box.unique("player_id", keep="last"), NOW,
        )  # fmt: skip
        names = {player: row["player_name"] for (_, player), (_, row) in forecast.people.items()}
        save_pairs(connection, DAY.isoformat(), board, find_pairs(board, NOW), names, NOW)
        connection.execute(
            "UPDATE pairs SET checked_at = '2026-02-09T20:06:00+00:00', over_later = over_price, "
            "under_later = CASE id % 9 WHEN 0 THEN NULL WHEN 1 THEN under_price - 0.1 "
            "ELSE under_price END WHERE id % 11"
        )
        first, second = forecast.schedule["game_id"].to_list()[:2]
        # Two of the three games are over. Everyone repeats his latest game.
        over = box.unique("player_id", keep="last").drop("game_id")
        over = over.join(forecast.players.select("player_id", "game_id"), on="player_id")
        done = over.filter(pl.col("game_id").is_in([first, second]))
        grade(connection, done, NOW)
        grade_forecasts(connection, done, NOW)
        grade_pairs(connection, done, NOW)
        earlier(connection)
    live = Live(settings)
    live.snapshot = Snapshot(NOW, forecast, board, rated, since, later)
    play(live, forecast)
    live.problem = None
    return live


def earlier(connection: database.Connection) -> None:
    """The finished picks again on 60 earlier days, with other prices, so that days differ."""
    names = [row[1] for row in connection.execute("PRAGMA table_info(picks)")][1:]
    changed = {
        "day": "date(day, ?)",
        "result": "CASE WHEN (id * 7 + ?) % 9 < 4 THEN 'won' ELSE 'lost' END",
    }
    wanted = ", ".join(changed.get(name, name) for name in names)
    for back in range(1, 90):
        if back % 3:
            connection.execute(
                f"INSERT INTO picks ({', '.join(names)}) SELECT {wanted} FROM picks "
                "WHERE recommended AND result IS NOT NULL AND day = ? AND (id + ?) % 4 = 0",
                (f"-{back} days", back * back, DAY.isoformat(), back),
            )

    names = [row[1] for row in connection.execute("PRAGMA table_info(pairs)")][1:]
    changed = {"day": "date(day, ?)", "game_id": "game_id + ?"}
    wanted = ", ".join(changed.get(name, name) for name in names)
    for back in range(1, 12):
        connection.execute(
            f"INSERT INTO pairs ({', '.join(names)}) SELECT {wanted} FROM pairs "
            "WHERE actual IS NOT NULL AND day = ? AND (id + ?) % 4 = 0",
            (f"-{back} days", 1000 * back, DAY.isoformat(), back),
        )


def play(live: Live, forecast: tonight.Forecast) -> None:
    """One game over, one in the third quarter, and one that starts in 40 minutes."""
    board, now = live.scores, datetime.now(UTC)
    board.remember(forecast, NOW)
    done, on, coming = board.cards[:3]
    starts = {done.game_id: -3.0, on.game_id: -1.4, coming.game_id: 0.67}
    board._cards = {
        card.game_id: card.model_copy(update={"start": now + timedelta(hours=starts[card.game_id])})
        for card in board.cards[:3]
    }

    def row(card: Card, status: str, home: int, away: int, **more: str) -> dict[str, Any]:
        return {"id": str(card.game_id), "home_team": card.home_name, "away_team": card.away_name,
                "commence_time": board._cards[card.game_id].start.isoformat(), "status": status,
                "home_score": home, "away_score": away, **more}  # fmt: skip

    def share(card: Card, part: float) -> dict[str, Any]:
        kinds = {feed: ours for feed, ours in FEED.items() if ours != "fouls"}
        stats = [
            {"player_name": each.player_name, "stat_type": feed,
             "stat_value": round(part * each.expected[ours])}
            for each in card.players for feed, ours in kinds.items()
        ]  # fmt: skip
        return {"stats": stats}

    points = [round(each.expected["pts"]) for each in done.players]
    board.update([row(done, "final", sum(points) - 100, 100),
                  row(on, "in_progress", 70, 61, period="Q3", clock="4:12"),
                  row(coming, "upcoming", 0, 0)], now)  # fmt: skip
    board.update_players(done.game_id, share(done, 1))
    board.update_players(on.game_id, share(on, 0.5))


def prices(forecast: tonight.Forecast) -> Iterator[Any]:
    chance = random.Random(1)
    games = {row["game_id"]: row for row in forecast.schedule.iter_rows(named=True)}
    bets = [
        (Bet(row["game_id"], market, Side.OVER, line, row["player_id"]), row["player_name"])
        for row in forecast.players.iter_rows(named=True)
        for market in STAT_OF
        for line in (
            [0.5]
            if market in YES_OR_NO
            else [max(0.5, int(row[f"expected_{STAT_OF[market]}"]) + step) for step in (-3.5, 0.5)]
        )
    ]
    for game in games:
        for market in (*GAME_MARKETS, *TEAM_TOTALS):
            side = Side.HOME if market in (Market.MONEYLINE, Market.SPREAD) else Side.OVER
            line = {Market.MONEYLINE: None, Market.SPREAD: -2.5, Market.TOTAL: 230.5}
            bets.append((Bet(game, market, side, line.get(market, 115.5), None), None))
    opposite = {Side.OVER: Side.UNDER, Side.HOME: Side.AWAY}
    for bet, player in dict.fromkeys(bets):
        ours = judge(forecast, bet).chance
        for book in NAMES.keys() - TYPED_ONLY.keys():
            fair = min(0.95, max(0.05, ours + chance.uniform(-0.06, 0.04)))
            for side, share in ((bet.side, fair), (opposite[bet.side], 1 - fair)):
                paid = min(0.98, share * 1.04)
                price = -100 * paid / (1 - paid) if paid > 0.5 else 100 * (1 - paid) / paid
                line = bet.line
                if bet.market is Market.SPREAD and side is Side.AWAY and line is not None:
                    line = -line
                game = games[bet.game_id]
                yield quote(
                    event_id=str(bet.game_id), home_team=game["home_name"],
                    away_team=game["away_name"], book=book, market=bet.market, side=side,
                    player=player or "", line=line, american=round(price), seen_at=NOW,
                    commence_time=NOW + timedelta(hours=3),
                )  # fmt: skip


@contextmanager
def served(port: int) -> Iterator[None]:
    folder = Path(tempfile.mkdtemp())
    jobs = Jobs(
        upcoming=lambda: [{"name": "training", "at": datetime.now(UTC)}],
        running=lambda: False,
        start=lambda job: True,
    )
    # The made-up day is long past, and a game that has started cannot be bet on.
    api.starts_at = lambda *_: datetime.now(UTC) + timedelta(hours=2)
    api.find_pairs = lambda board, _, *boost: find_pairs(board, board.now, *boost)
    api.turn_bonus_into_cash = lambda board, _, at: turn_bonus_into_cash(board, board.now, at)
    api.find_other_side = lambda board, _, *bet: find_other_side(board, board.now, *bet)
    app = api.create_app(made_up_app(folder), jobs=jobs)
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    try:
        yield
    finally:
        server.should_exit = True
        thread.join()
        shutil.rmtree(folder, ignore_errors=True)


class Crawler:
    def __init__(self, page: Page, address: str, where: str) -> None:
        self.page, self.address, self.where = page, address, where
        self.found: dict[str, str] = {}  # what is wrong -> where it was first seen
        self.steps = 0
        self.doing = "opening"
        page.on("pageerror", lambda error: self.report(f"error in the page: {error}"))
        page.on("console", self.logged)
        page.on("response", lambda reply: self.answered(reply.status, reply.url))

    def report(self, problem: str) -> None:
        if problem not in self.found:
            self.found[problem] = f"{self.where}, {self.doing}"
            print(f"- {problem}\n    {self.found[problem]}", flush=True)

    def logged(self, message: ConsoleMessage) -> None:
        if message.type == "error":
            self.report(f"console: {message.text}")

    def answered(self, status: int, url: str) -> None:
        if status >= 400:
            self.report(f"the service answered {status} to {url.removeprefix(self.address)}")

    def check(self) -> None:
        self.steps += 1
        self.page.wait_for_timeout(40)
        for problem in self.page.evaluate("look()"):
            self.report(problem)

    def agree(self) -> None:
        """Parlays follow the bets a moment later, so give them that moment."""
        self.page.wait_for_timeout(450)
        for problem in self.page.evaluate("agree()"):
            self.report(problem)

    def open(self, screen: str) -> None:
        self.doing = f"{screen}, opening"
        self.page.goto("about:blank")
        self.page.goto(f"{self.address}/#{screen}")
        self.page.wait_for_selector("main h1")
        self.check()

    def controls(self) -> list[Locator]:
        """What can be pressed right now, with at most three of a kind."""
        root = "dialog[open]" if self.page.locator("dialog[open]").count() else "body"
        everything = self.page.locator(root).locator("button, a, summary, input[type=checkbox]")
        kinds = everything.evaluate_all(
            """nodes => nodes.map(node => node.checkVisibility()
                ? node.className + (node.dataset.id ?? node.closest("[aria-label]")?.ariaLabel)
                : null)"""
        )
        chosen, counts = [], dict.fromkeys(kinds, 0)
        for at, kind in enumerate(kinds):
            if kind is not None and counts[kind] < 3:
                counts[kind] += 1
                chosen.append(everything.nth(at))
        return chosen

    def press(self, control: Locator) -> None:
        try:
            name = control.evaluate("node => (node.ariaLabel || node.textContent || '').trim()")
            self.doing = f"{self.page.url.split('#')[-1]}, pressing “{name[:50]}”"
            # An open explanation covers what is under it until the next press anywhere.
            self.page.evaluate("document.querySelector('.tip:popover-open')?.hidePopover()")
            # A mouse opens a "?" on arrival, and on a phone a long text then lies over its button.
            touch = self.where == "phone" and control.evaluate("node => node.matches('.help')")
            control.tap(timeout=1500) if touch else control.click(timeout=1500)
        except Error as error:
            if "intercepts pointer events" in str(error):
                self.report(f"something covers “{name[:50]}”")
            return  # otherwise it went away in the meantime
        self.check()

    def press_everything(self, screen: str) -> None:
        self.open(screen)
        for at in range(len(self.controls())):
            now = self.controls()
            if at >= len(now):  # fewer than before, or the screen is still being drawn
                self.page.wait_for_timeout(600)
                now = self.controls()
            if at >= len(now):
                break
            self.press(now[at])
            if self.page.locator("dialog[open]").count():
                for inside in range(len(self.controls())):
                    if not self.page.locator("dialog[open]").count():
                        break
                    if inside < len(self.controls()):
                        self.press(self.controls()[inside])
                self.page.keyboard.press("Escape")
            if self.page.url.split("#")[-1] != screen:
                self.open(screen)

    def slide_and_type(self, screen: str) -> None:
        self.open(screen)
        sliders = self.page.locator("input[type=range]:visible")
        for at in range(sliders.count()):
            for key in ("Home", "End", "ArrowLeft", "PageDown"):
                if at >= sliders.count():
                    break  # it was in the details of a bet that is no longer shown
                slider = sliders.nth(at)
                label = slider.get_attribute("aria-label")
                self.doing = f"{screen}, moving “{label}” with {key}"
                # A dragged line has another chance than the bet it started from.
                if label == "Drag the line":
                    self.page.evaluate("window.moved = true")
                slider.press(key)
                self.check()
                self.agree() if screen in ("picks", "both") else None
        fields = self.page.locator("input:not([type=range]):not([type=checkbox]):visible")
        for at in range(fields.count()):
            for text in ODD_INPUTS:
                if at >= fields.count():
                    break
                self.doing = f"{screen}, typing “{text}”"
                field = fields.nth(at)
                if field.get_attribute("type") == "number" and re.search(r"[^-\d.e]", text):
                    continue
                field.fill(text)
                field.press("Tab")
                self.page.wait_for_timeout(120)
                self.check()

    def filters(self) -> None:
        """Every sportsbook, kind of bet and order on Today must show what it says."""
        self.open("picks")
        self.agree()
        for group in ("Sportsbook", "Kinds of bet", "Sort by"):
            choices = self.page.locator(f'[aria-label="{group}"] button')
            for at in range(choices.count()):
                self.press(choices.nth(at))
                self.agree()

    def build(self) -> None:
        """Fill the slip with players and game lines, at every sportsbook."""
        self.open("build")
        for name in ("shai", "robert", "towns", "player 2", "player 5", "player 6", "player 4"):
            self.doing = f"build, adding {name}"
            self.page.locator('[data-id="search"]').fill(name)
            self.page.locator(".found-player").first.click()
            self.page.locator(".builder .button.filled").click()
            self.page.wait_for_timeout(250)
            self.check()
        shown = self.page.locator("#nav .badge:not(.live)").text_content()
        if shown != str(self.page.locator(".slip > li").count()):
            self.report(f"the menu says {shown} bets, the list has another number")
        self.page.locator("summary", has_text="Choose which apps").click()
        for chip in self.page.locator('[aria-label="Rate it at"] button').all():
            if chip.get_attribute("aria-pressed") == "false":
                self.press(chip)
                self.page.wait_for_timeout(200)
        self.slide_prices()

    def diary(self) -> None:
        """Write down a pair and a pick, with nonsense first, and take one out again."""
        self.open("both")
        self.page.locator(".pair button", has_text="I placed both").first.click()
        for text in ("", "x", "-5", "1e9"):
            self.doing = f"diary, typing the stake “{text}”"
            self.page.locator("dialog input").nth(1).fill(text)
            self.page.locator("dialog button", has_text="Save").click()
            self.page.wait_for_timeout(200)
            self.check()
            if not self.page.locator("dialog[open] .notice.bad").count():
                self.report("a stake that makes no sense was accepted")
        self.page.locator("dialog input").nth(1).fill("12,50")
        self.save_bet(2)
        self.open("picks")
        self.page.locator(".card.pick").first.click()
        self.page.locator("button:visible", has_text="I placed this").first.click()
        self.save_bet(3)
        self.page.locator(".endings .icon-button").first.click()
        self.check()
        self.page.locator("dialog button", has_text="Remove").click()
        self.page.wait_for_timeout(400)
        self.check()
        if self.page.locator(".endings.placed > li").count() != 2:
            self.report("the bet that was removed is still there")

    def save_bet(self, total: int) -> None:
        self.doing = "diary, saving"
        self.page.locator("dialog button", has_text="Save").click()
        self.page.wait_for_selector("dialog", state="hidden")
        self.page.wait_for_selector(".endings.placed")
        self.page.wait_for_timeout(400)
        self.check()
        if self.page.locator(".endings.placed > li").count() != total:
            self.report(f"the list of placed bets should have {total}")

    def slide_prices(self) -> None:
        for text in ODD_INPUTS:
            field = self.page.locator(".app-row input:visible").first
            self.doing = f"build, typing the price “{text}”"
            field.fill(text)
            field.press("Tab")
            self.page.wait_for_timeout(200)
            self.check()

    def pictures(self, folder: Path) -> None:
        """What only eyes can judge. Every screen from top to bottom, and every kind of dialog."""

        def take(name: str) -> None:
            self.page.wait_for_timeout(300)
            file = folder / f"{self.where.replace(', ', '-')}-{name}.png"
            self.page.screenshot(path=file, full_page=True)

        for screen in SCREENS:
            self.open(screen)
            take(screen)
        self.page.get_by_label("Settings").click()
        take("settings")
        for screen, at in (("picks", 1), ("both", 0), ("results", 0)):
            self.open(screen)
            mark = self.page.locator(".help:visible").nth(at)
            # A mouse opens the text on arrival, and on a phone a long one lies over its button.
            mark.tap() if self.where == "phone" else mark.click()
            take(f"{screen}-help")
        self.open("both")
        for at, name in ((1, "both-boost"), (2, "both-bonus")):
            self.page.locator('[aria-label="Offer"] button').nth(at).click()
            self.page.wait_for_timeout(500)
            take(name)
        self.page.locator('[aria-label="Offer"] button').first.click()
        self.open("results")
        self.page.locator('[aria-label="Part"] button').nth(1).click()
        self.page.wait_for_timeout(500)
        take("results-pairs")
        self.page.evaluate(
            "sessionStorage.slip = JSON.stringify(JSON.parse(sessionStorage.slip).slice(0, 1))"
        )
        self.open("build")
        take("build-one")
        self.open("games")
        self.page.locator(".game.upcoming summary").first.click()
        self.page.locator("button.player:visible").first.click()
        take("player")
        self.open("picks")
        self.page.locator(".card.pick").first.click()
        take("bet")

    def restart(self) -> None:
        """Every screen must come back by itself after the app was started again."""
        status = "**/api/status"
        ready = {"updated_at": None, "problem": "getting ready"}
        for screen, there in (("picks", ".card.pick"), ("games", ".game"), ("build", ".builder")):
            self.doing = f"{screen}, starting the app again"
            self.page.route(
                status, lambda route: route.fulfill(json={**route.fetch().json(), **ready})
            )
            self.open(screen)
            self.page.unroute(status)
            try:
                self.page.wait_for_selector(there, timeout=8000)
            except Error:
                self.report("it stays at Getting ready")
            self.check()

    def message(self) -> None:
        """A new pick is told once, and only at the betting apps the user has."""
        self.doing = "a message about a new pick"
        self.open("picks")
        self.page.evaluate("""() => {
            window.shown = [];
            window.Notification = class {
                static permission = "granted";
                static requestPermission = async () => "granted";
                constructor(title, options) { shown.push(`${title}: ${options.body}`); }
                close() {}
            };
        }""")
        self.page.locator('button[aria-label="Settings"]').click()
        self.page.get_by_label("Show a message when there is a new pick").check()
        self.check()
        self.page.keyboard.press("Escape")
        status = "**/api/status"

        def later(route: Any) -> None:
            real = route.fetch().json()
            new = [
                {"book": book, "label": label, "price": 1.95, "found_at": "2999-01-01T00:00:00Z"}
                for book, label in (("fanduel", "Someone over 9.5 points"), ("not mine", "Other"))
            ]
            real["updated_at"] = datetime.now(UTC).isoformat()
            route.fulfill(json={**real, "newest": new + real["newest"]})

        self.page.route(status, later)
        for _ in range(2):
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            self.page.wait_for_timeout(700)
        self.page.unroute(status)
        shown = self.page.evaluate("shown")
        if shown != ["New pick: Someone over 9.5 points, 1.95 at FanDuel"]:
            self.report(f"the messages about new picks were {shown}")
        self.page.locator('button[aria-label="Settings"]').click()
        self.page.get_by_label("Show a message when there is a new pick").uncheck()
        self.page.keyboard.press("Escape")

    def wander(self, steps: int, seed: int) -> None:
        """Whatever comes to mind, without ever starting over."""
        choose = random.Random(seed)
        self.open("picks")
        for _ in range(steps):
            what = choose.random()
            inside = "dialog[open] " if self.page.locator("dialog[open]").count() else ""
            sliders = self.page.locator(f"{inside}input[type=range]:visible")
            fields = self.page.locator(f"{inside}label.field input:visible")
            if what < 0.08:
                self.page.keyboard.press(choose.choice(["Escape", "Tab", "Enter"]))
            elif what < 0.13:
                self.doing = "going back or loading again"
                self.page.go_back() if choose.random() < 0.5 else self.page.reload()
                if self.page.url == "about:blank":  # back past the first screen
                    self.page.go_forward()
                self.page.wait_for_selector("main h1")
                self.page.wait_for_load_state("networkidle")  # until the old screen is gone
            elif what < 0.28 and (inputs := (sliders if what < 0.2 else fields).all()):
                try:
                    if what < 0.2:
                        choose.choice(inputs).press(choose.choice(["Home", "End"]), timeout=1500)
                    else:
                        choose.choice(inputs).fill(choose.choice(ODD_INPUTS), timeout=1500)
                except Error:
                    continue  # redrawn in the meantime, or a field for numbers only
            elif controls := self.controls():
                self.press(choose.choice(controls))
                continue
            self.doing = "wandering"
            self.check()


def crawl(
    address: str, browser: Any, name: str, dark: bool, steps: int, folder: Path | None
) -> Crawler:
    width, height = SIZES[name]
    context = browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme="dark" if dark else "light",
        reduced_motion="reduce",
        has_touch=name == "phone",
    )
    context.add_init_script(path=Path(__file__).with_suffix(".js"))
    page = context.new_page()
    page.set_default_timeout(8000)
    crawler = Crawler(page, address, f"{name}{', dark' if dark else ''}")
    parts: list[Callable[[], None]] = [
        crawler.filters,
        crawler.diary,
        crawler.build,
        crawler.restart,
        crawler.message,
    ]
    for screen in SCREENS:
        parts.append(partial(crawler.press_everything, screen))
        parts.append(partial(crawler.slide_and_type, screen))
    if folder:
        parts.insert(3, partial(crawler.pictures, folder))
    parts.append(partial(crawler.wander, steps, seed=width))
    for part in parts:
        started = time.monotonic()
        try:
            part()
        except Error as error:
            crawler.report(f"stuck: {str(error).splitlines()[0]}")
        print(f"{name}: {time.monotonic() - started:.0f} s, {crawler.steps} steps", flush=True)
    context.close()
    return crawler


def ask_nonsense(address: str, count: int, seed: int) -> set[str]:
    """Send the service bets that no screen would, and sensible ones in between."""
    choose = random.Random(seed)
    found = set()
    with httpx.Client(base_url=address, timeout=30, headers={"X-App": "1"}) as web:
        games = web.get("/api/games").json()

        def bet() -> dict[str, Any]:
            game = choose.choice(games)
            player = choose.choice(game["players"])["player_id"]
            return {
                "game_id": choose.choice([game["game_id"]] * 9 + [0, -1, 10**18, "x", None]),
                "market": choose.choice(
                    [*Market, "nonsense"] if choose.random() < 0.1 else [*Market]
                ),
                "side": choose.choice([*Side]),
                "line": choose.choice(
                    [0.5, 1, 7.5, 22.5, 230.5, None, 0, -5.5, -100, 400, 0.1, 1e308]
                ),
                "player_id": choose.choice([player] * 8 + [None, 0, -1, 10**30]),
            }

        for _ in range(count):
            bets = [bet() for _ in range(choose.choice([0, 1, 1, 2, 2, 3, 6, 7]))]
            stranger = f"{choose.choice([0, -1, 10**20, 'x'])}/{choose.randint(-1, 9)}"
            prices = [choose.choice([None, *ODD_INPUTS]) for _ in bets]
            books = choose.sample([*NAMES, "nowhere"], choose.randint(1, 4))
            typed = {"legs": prices, "parlay": choose.choice([None, *ODD_INPUTS])}
            path, body = choose.choice(
                [
                    ("/api/rate", {"legs": bets, "books": dict.fromkeys(books, typed)}),
                    ("/api/rate", {"legs": bets, "books": dict.fromkeys(books, {})}),
                    (f"/api/parlays/{books[0]}", {"bets": bets}),
                    (f"/api/board/{books[0]}", None),
                    ("/api/diary", {"bets": [{**each, "book": books[0], "price": prices[0],
                     "stake": choose.choice([10, 0, -1, "x", 1e300])} for each in bets]}),
                    (f"/api/diary/{stranger.split('/')[0]}/remove", {}),
                    (f"/api/player/{stranger}", None),
                    (f"/api/{choose.choice(PAGES)}", None),
                ]
            )  # fmt: skip
            reply = web.post(path, json=body) if body else web.get(path)
            if reply.status_code >= 500:
                found.add(f"the service answered {reply.status_code} to {path} {json.dumps(body)}")
            for single in reply.json().get("judged", []) if path == "/api/rate" else []:
                if not 0 <= single["chance"] <= 1 or not 0 <= single["push"] <= 1:
                    found.add(f"a chance of {single['chance']} for {single}")
                if single["market"] in STAT_OF and (single["line"] or 0) < 0:
                    found.add(f"a chance for a line below zero: {single['label']}")
                sides = (
                    {Side.HOME, Side.AWAY}
                    if single["market"] in WINNERS
                    else {Side.OVER, Side.UNDER}
                )
                if single["side"] not in sides:
                    found.add(f"a chance for a bet that does not exist: {single['label']}")
    return found


def pester(address: str) -> int:
    """Eight at once, as when a phone and a computer are both open during an update."""
    with ThreadPoolExecutor(8) as pool:
        found = set().union(*pool.map(partial(ask_nonsense, address, 150), range(8)))
    for problem in sorted(found)[:12]:
        print(f"- {problem}")
    print(f"service: 1200 requests, {len(found)} problems", flush=True)
    return bool(found)


def one_size(name: str, address: str, steps: int, folder: Path | None) -> int:
    with sync_playwright() as driver:
        for channel in ("chrome", "msedge"):
            try:
                browser = driver.chromium.launch(channel=channel)
                break
            except Error:
                continue
        else:
            print("Chrome or Edge is needed.")
            return 2
        crawler = crawl(address, browser, name, name == "tablet", steps, folder)
        browser.close()
    print(f"{name}: {crawler.steps} steps, {len(crawler.found)} problems", flush=True)
    return bool(crawler.found)


def main() -> int:
    options = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    options.add_argument("--size", choices=[*SIZES, "none"], help="only this size")
    options.add_argument("--port", type=int, default=8399)
    options.add_argument("--steps", type=int, default=150, help="random steps at each size")
    options.add_argument("--pictures", type=Path, help="also save pictures in this folder")
    chosen = options.parse_args()
    if chosen.pictures:
        chosen.pictures.mkdir(parents=True, exist_ok=True)
    logging.disable(logging.CRITICAL)
    address = f"http://127.0.0.1:{chosen.port}"
    sizes = [size for size in SIZES if chosen.size in (None, size)]
    with served(chosen.port), ProcessPoolExecutor(len(SIZES), get_context("spawn")) as pool:
        each = partial(one_size, address=address, steps=chosen.steps, folder=chosen.pictures)
        results = pool.map(each, sizes)
        return max([*results, pester(address)])


if __name__ == "__main__":
    sys.exit(main())
