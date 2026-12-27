"""Phase 1's exit test: do the feed's prices match the betting apps in Ontario?

`write_sheet` lists current bets to look up by hand. `score_sheet` compares the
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


@dataclass(frozen=True)
class BookResult:
    book: str
    compared: int
    same_line: int
    same_price: int
    average_gap: float  # mean payout difference in percent, where lines match

    @property
    def passed(self) -> bool:
        """At least 15 bets checked, nearly all on the same line at a close price."""
        if self.compared < 15:
            return False
        return self.same_line / self.compared >= 0.9 and self.average_gap <= 1.0


def write_sheet(
    connection: Connection, path: Path, now: datetime, per_book: int = 15, seed: int | None = None
) -> int:
    rows = connection.execute(
        "SELECT book, away_team || ' at ' || home_team, commence_time, market, player, side, "
        "line, american, last_polled FROM odds_quotes WHERE is_current AND NOT suspended "
        "AND source = 'propline' AND commence_time > %s AND last_polled > %s - interval '15 min' "
        "ORDER BY id",
        [now, now],
    ).fetchall()
    by_book = defaultdict(list)
    for row in rows:
        by_book[row[0]].append(row)
    chooser = random.Random(seed)
    chosen = []
    for book in sorted(by_book):
        props = [row for row in by_book[book] if row[3] in PLAYER_MARKETS]
        games = [row for row in by_book[book] if row[3] not in PLAYER_MARKETS]
        picked = chooser.sample(props, min(len(props), per_book * 2 // 3))
        picked += chooser.sample(games, min(len(games), per_book - len(picked)))
        chosen += sorted(picked, key=lambda row: (row[2], row[1], row[3]))
    with path.open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.writer(out)
        writer.writerow([*FIELDS, *BLANK])
        writer.writerows(
            [*("" if value is None else value for value in row), "", ""] for row in chosen
        )
    return len(chosen)


def score_sheet(path: Path) -> list[BookResult]:
    by_book = defaultdict(list)
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            if row["app_price"].strip():
                by_book[row["book"]].append(row)
    results = []
    for book, rows in sorted(by_book.items()):
        matched = [
            row for row in rows if not row["line"] or float(row["line"]) == _number(row["app_line"])
        ]
        gaps = [
            abs(_payout(row["app_price"]) / _payout(row["feed_price"]) - 1) * 100 for row in matched
        ]
        results.append(
            BookResult(
                book=book,
                compared=len(rows),
                same_line=len(matched),
                same_price=sum(
                    # Decimal prices are shown to two places: 1.91 is -110.
                    abs(_payout(row["app_price"]) - _payout(row["feed_price"])) < 0.006
                    for row in matched
                ),
                average_gap=sum(gaps) / len(gaps) if gaps else float("inf"),
            )
        )
    return results


def _number(text: str) -> float | None:
    return float(text) if text.strip() else None


def _payout(text: str) -> float:
    """Accepts American (-110, +120) or decimal (1.91) prices, as the apps offer both."""
    value = float(text)
    return value if 1 < value < 100 else american_to_decimal(value)
