"""Tonight's games as they happen: what we predicted, the score, and what we expect now.

The forecast moves on to the next day once the last game has started. This keeps tonight's
games until noon the day after, on disk too, so a restart in the middle of a game loses nothing.
"""

import logging
import re
import threading
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import polars as pl
from pydantic import BaseModel, Field, ValidationError

from nba_picks.model.features import SMALL_STATS, STATS
from nba_picks.model.live import GAME, Outlook, final_numbers, outlook
from nba_picks.model.tonight import Forecast
from nba_picks.service import explore
from nba_picks.stats.names import nickname, plain_name

log = logging.getLogger(__name__)
EASTERN = ZoneInfo("America/New_York")
SHOWN = [*STATS, *SMALL_STATS]
FEED = {
    "minutes": "minutes", "points": "pts", "rebounds": "reb", "assists": "ast", "threes": "fg3m",
    "steals": "stl", "blocks": "blk", "turnovers": "tov", "personal_fouls": "fouls",
}  # fmt: skip
OVER = 5  # quarters read: the final numbers
LONGEST = timedelta(hours=5)
PATIENCE = 5  # requests spent on final numbers that do not add up

Status = Literal["upcoming", "live", "final", "postponed"]


class Person(BaseModel):
    player_id: int
    player_name: str
    is_home: bool
    expected: dict[str, float]  # before the game
    now: dict[str, float] = Field(default_factory=dict)


class Card(BaseModel):
    game_id: int
    day: date
    start: datetime
    home_name: str
    away_name: str
    margin: float  # before the game, like the next two
    total: float
    home_wins: float
    players: list[Person]
    event: str | None = None  # the feed's name for the game
    status: Status = "upcoming"
    home_score: int = 0
    away_score: int = 0
    left: float | None = None  # minutes; empty if the feed's clock could not be read
    clock: str = ""  # such as "3rd quarter, 4:12 left"
    quarters_read: int = 0  # how many quarters the players' numbers cover
    left_then: float = GAME  # and the minutes that were left when they were read
    margin_then: float = 0.0
    tries: int = 0  # final numbers that did not add up yet

    @property
    def quarters(self) -> int:
        """How many quarters are over."""
        if self.status == "final":
            return OVER
        return int((GAME - self.left) // 12) if self.left is not None else 0

    @property
    def wants_numbers(self) -> bool:
        return self.event is not None and self.quarters > self.quarters_read

    @property
    def close_finish(self) -> bool:
        late = self.status == "live" and self.left is not None and self.left <= 6
        return late and abs(self.home_score - self.away_score) <= 10


class Saved(BaseModel):
    cards: list[Card] = Field(default_factory=list)


ORDINALS = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}


def read_clock(period: Any, clock: Any) -> tuple[float | None, str]:
    """Minutes left in the game, and the same in words."""
    name, text = str(period or "").strip().lower(), str(clock or "").strip()
    if "half" in name:
        return 24.0, "Halftime"
    found = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text)
    minutes = int(found[1] or 0) + float(found[2]) / 60 if found else None
    if "ot" in name or "overtime" in name:
        return minutes, f"Overtime, {text} left" if text else "Overtime"
    quarter = re.search(r"[1-4]", name)
    if quarter is None or minutes is None or minutes > 12:
        return None, ""
    number = int(quarter[0])
    left = 12 * (4 - number) + minutes
    if minutes == 0:
        return left, "Halftime" if number == 2 else f"End of the {ORDINALS[number]} quarter"
    return left, f"{ORDINALS[number]} quarter, {text} left"


def starts_at(day: date, tip_hour: float) -> datetime:
    """Tip-off hours count from midnight in New York."""
    return (datetime.combine(day, time(), EASTERN) + timedelta(hours=tip_hour)).astimezone(UTC)


class Scoreboard:
    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "tonight.json"
        self._lock = threading.Lock()
        self._cards: dict[int, Card] = {}
        self.updated_at: datetime | None = None
        if self._path.exists():
            try:
                saved = Saved.model_validate_json(self._path.read_text(encoding="utf-8"))
                self._cards = {card.game_id: card for card in saved.cards}
            except (OSError, ValidationError) as error:
                log.warning("tonight.json could not be read: %s", type(error).__name__)

    @property
    def cards(self) -> list[Card]:
        return sorted(self._cards.values(), key=lambda card: (card.start, card.game_id))

    def _replace(self, cards: dict[int, Card]) -> None:
        """Readers always see a complete set, since cards are swapped and never changed."""
        self._cards = cards
        saved = Saved(cards=self.cards).model_dump_json()
        partial = self._path.with_suffix(".partial")
        partial.write_text(saved, encoding="utf-8")
        partial.replace(self._path)

    def remember(self, forecast: Forecast, now: datetime) -> None:
        """Keep the newest prediction made before each game starts."""
        oldest = (now.astimezone(EASTERN) - timedelta(hours=12)).date()
        with self._lock:
            cards = {key: card for key, card in self._cards.items() if card.day >= oldest}
            for game in forecast.schedule.iter_rows(named=True):
                key = game["game_id"]
                start = starts_at(forecast.day, game["tip_hour"])
                if key in cards and (cards[key].status != "upcoming" or start <= now):
                    continue
                expected = explore.game(forecast, key)
                cards[key] = Card(
                    game_id=key, day=forecast.day, start=start,
                    home_name=game["home_name"], away_name=game["away_name"],
                    home_wins=forecast.home_wins_by_more_than(key, 0),
                    margin=expected["expected_margin"], total=expected["expected_total"],
                    players=_people(forecast, key),
                )  # fmt: skip
            self._replace(cards)

    def playing(self, now: datetime) -> bool:
        """Whether any game is on, or has final numbers still to come."""
        return any(
            card.start <= now < card.start + LONGEST
            and (card.status in ("upcoming", "live") or card.wants_numbers)
            for card in self.cards
        )

    def is_over(self, event: str, start: datetime, now: datetime) -> bool:
        """For settling bets: also true if we lost sight of the game."""
        done = any(card.event == event and card.status == "final" for card in self.cards)
        return done or now > start + LONGEST

    def update(self, payload: Any, now: datetime) -> None:
        """Take over the scores. One odd game does not stop the others."""
        with self._lock:
            cards = dict(self._cards)
            for row in payload:
                try:
                    start = datetime.fromisoformat(row["commence_time"])
                    teams = nickname(row["home_team"]), nickname(row["away_team"])
                    for card in self._cards.values():
                        ours = nickname(card.home_name), nickname(card.away_name)
                        if ours == teams and abs(card.start - start) < timedelta(hours=8):
                            cards[card.game_id] = card.model_copy(update=_state(row))
                except (KeyError, TypeError, ValueError, AttributeError) as error:
                    log.warning("a score could not be read: %s: %s", type(error).__name__, error)
            self._replace(cards)
            self.updated_at = now

    def update_players(self, game_id: int, payload: Any) -> bool:
        """Take over everyone's numbers so far. False if they are not complete yet."""
        found: dict[str, dict[str, float]] = {}
        for row in payload["stats"]:
            if row["player_name"] and row["stat_type"] in FEED and row["stat_value"] is not None:
                person = found.setdefault(plain_name(row["player_name"]), {})
                person[FEED[row["stat_type"]]] = float(row["stat_value"])
        scored = sum(person.get("pts", 0) for person in found.values())
        with self._lock:
            card = self._cards[game_id]
            wrong = card.status == "final" and scored != card.home_score + card.away_score
            if wrong and card.tries < PATIENCE:
                # The score can be final a little before every player's numbers are.
                again = card.model_copy(update={"tries": card.tries + 1})
                self._replace(self._cards | {game_id: again})
                return False
            people = [
                each.model_copy(update={"now": found.get(plain_name(each.player_name), {})})
                for each in card.players
            ]
            change = {
                "players": people, "quarters_read": card.quarters,
                "left_then": 0.0 if card.status == "final" else card.left or 0.0,
                "margin_then": float(card.home_score - card.away_score),
            }  # fmt: skip
            self._replace(self._cards | {game_id: card.model_copy(update=change)})
        return True

    def view(self) -> list[dict[str, Any]]:
        return [_show(card) for card in self.cards]


def _people(forecast: Forecast, game_id: int) -> list[Person]:
    rows = forecast.players.filter(pl.col("game_id") == game_id)
    return [
        Person(
            player_id=row["player_id"], player_name=row["player_name"], is_home=row["is_home"],
            expected={name: row[f"expected_{name}"] for name in ("minutes", *SHOWN)},
        )
        for row in rows.sort("expected_minutes", descending=True).iter_rows(named=True)
    ]  # fmt: skip


def _state(row: dict[str, Any]) -> dict[str, Any]:
    """What the feed says about a game now, in the terms of a card."""
    known = {"in_progress": "live", "final": "final", "upcoming": "upcoming"}
    status = known.get(row["status"], "postponed" if "post" in row["status"] else "upcoming")
    change: dict[str, Any] = {"event": row["id"], "status": status}
    if row.get("home_score") is not None and row.get("away_score") is not None:
        change |= {"home_score": int(row["home_score"]), "away_score": int(row["away_score"])}
    left, words = read_clock(row.get("period"), row.get("clock"))
    if status == "live":
        change |= {"left": left, "clock": words}
    elif status == "final":
        change |= {"left": 0.0, "clock": ""}
    return change


def _points(expected: Outlook) -> dict[str, float]:
    home = (expected.total + expected.margin) / 2
    return {"home": home, "away": expected.total - home, "home_wins": expected.home_wins}


def _show(card: Card) -> dict[str, Any]:
    before = Outlook(card.margin, card.total, card.home_wins)
    now = None
    if card.status == "live" and card.left is not None:
        now = _points(outlook(before, card.home_score, card.away_score, card.left))
    players = []
    for each in card.players:
        shown: dict[str, Any] = {
            "player_id": each.player_id, "player_name": each.player_name,
            "is_home": each.is_home, "expected": each.expected,
        }  # fmt: skip
        if card.quarters_read:
            shown["now"] = each.now
            if card.quarters_read < OVER:
                shown["final"] = final_numbers(
                    each.expected, each.now, card.margin_then, card.left_then
                )
        players.append(shown)
    return {
        "game_id": card.game_id, "day": card.day, "starts_at": card.start,
        "home_name": card.home_name, "away_name": card.away_name, "status": card.status,
        "clock": card.clock, "home_score": card.home_score, "away_score": card.away_score,
        "before": _points(before), "now": now, "quarters_read": card.quarters_read,
        "players": players,
    }  # fmt: skip
