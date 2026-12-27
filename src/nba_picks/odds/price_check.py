"""Phase 1's exit test: do the feed's prices match the betting apps in Ontario?

`write_sheet` lists current bets to look up by hand. `score_sheets` compares the
prices typed in from the apps with the feed's.
"""

import csv
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nba_picks.odds.models import PLAYER_MARKETS
from nba_picks.odds.pricing import american_to_decimal
from nba_picks.storage.database import Connection

FIELDS = ["book", "game", "tip_off", "market", "player", "side", "line", "feed_price", "checked_at"]
BLANK = ["app_line", "app_price"]
NEEDED = 15


@dataclass(frozen=True)
class BookResult:
    book: str
    compared: int
    blank: int
    same_line: int
    same_price: int
    average_gap: float  # mean payout difference in percent, where lines match

    @property
    def verdict(self) -> str:
        """PASS needs enough bets, nearly all on the same line at a close price."""
        if self.compared < NEEDED:
            return "NEED MORE"
        close = self.same_line / self.compared >= 0.9 and self.average_gap <= 1.0
        return "PASS" if close else "FAIL"


def write_sheet(
    connection: Connection, path: Path, now: datetime, per_book: int = 20, seed: int | None = None
) -> int:
    """Pick random fresh bets from each book, two thirds of them player props."""
    rows = connection.execute(
        "SELECT book, away_team || ' at ' || home_team, commence_time, market, player, side, "
        "line, american, last_polled FROM odds_quotes WHERE is_current AND NOT suspended "
        "AND source = 'propline' AND commence_time > %(now)s "
        "AND least(last_polled, seen_at) > %(now)s - interval '15 min' ORDER BY id",
        {"now": now},
    ).fetchall()
    by_book = defaultdict(list)
    for row in rows:
        by_book[row[0]].append(row)
    chooser = random.Random(seed)
    chosen = []
    for book in sorted(by_book):
        props = [row for row in by_book[book] if row[3] in PLAYER_MARKETS]
        games = [row for row in by_book[book] if row[3] not in PLAYER_MARKETS]
        game_count = min(len(games), max(per_book // 3, per_book - len(props)))
        picked = chooser.sample(games, game_count)
        picked += chooser.sample(props, min(len(props), per_book - game_count))
        chosen += sorted(picked, key=lambda row: (row[2], row[1], row[3], row[4]))
    if not chosen:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    # Mode "x" refuses to overwrite a sheet that may already be filled in.
    with path.open("x", newline="", encoding="utf-8-sig") as out:
        writer = csv.writer(out)
        writer.writerow([*FIELDS, *BLANK])
        for row in chosen:
            writer.writerow([*("" if value is None else value for value in row), "", ""])
    return len(chosen)


def score_sheets(paths: list[Path]) -> list[BookResult]:
    by_book = defaultdict(list)
    for path in paths:
        with path.open(newline="", encoding="utf-8-sig") as source:
            for number, row in enumerate(csv.DictReader(source), start=2):
                try:
                    by_book[row["book"]].append(_compare(row))
                except ValueError:
                    raise ValueError(
                        f"{path.name} row {number}: cannot read app_line '{row['app_line']}' or "
                        f"app_price '{row['app_price']}'. Use numbers such as 27.5 and -110."
                    ) from None
    results = []
    for book, rows in sorted(by_book.items()):
        compared = [row for row in rows if row is not None]
        gaps = [gap for same_line, gap in compared if same_line]
        results.append(
            BookResult(
                book=book,
                compared=len(compared),
                blank=len(rows) - len(compared),
                same_line=len(gaps),
                # Decimal prices are shown to two places, so 1.91 is the same as -110.
                same_price=sum(gap < 0.3 for gap in gaps),
                average_gap=sum(gaps) / len(gaps) if gaps else float("inf"),
            )
        )
    return results


def _compare(row: dict[str, str]) -> tuple[bool, float] | None:
    """Whether the line matches, and the payout gap in percent. None if left blank."""
    if not row["app_price"].strip():
        return None
    app, feed = _payout(row["app_price"]), _payout(row["feed_price"])
    same_line = not row["line"] or (
        bool(row["app_line"].strip()) and float(row["app_line"]) == float(row["line"])
    )
    return same_line, abs(app / feed - 1) * 100


def _payout(text: str) -> float:
    """Accepts American (-110, +120, even) or decimal (1.91) prices, as the apps offer both."""
    if text.strip().lower() in ("even", "ev", "evs"):
        return 2.0
    value = float(text)
    return value if 1 < value < 100 else american_to_decimal(value)
