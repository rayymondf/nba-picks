"""When to spend the 1,000 free requests a day: mostly just before games, and during them."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
AWAKE = 9  # the hour at which the day's requests begin
PER_HOUR = 40  # what prices, injuries and lineups need on average


def between_prices(now: datetime, starts: Iterable[datetime]) -> int:
    """Minutes between two looks at the prices and injuries."""
    starts = list(starts)
    if not starts:
        return 3  # nothing known yet
    coming = [start - now for start in starts if start > now]
    if not coming:
        return 10  # every game has started
    if min(coming) <= timedelta(hours=1):
        return 2  # lineups and late injuries are confirmed now
    return 3 if min(coming) <= timedelta(hours=5) else 5


def between_scores(now: datetime, left: int, close_finish: bool) -> int:
    """Minutes between two looks at the live scores, which give way if requests run short."""
    if left < needed(now):
        return 5
    return 1 if close_finish else 2


def needed(now: datetime) -> int:
    """What the other jobs still need before the allowance starts again at midnight UTC."""
    reset = (now.astimezone(UTC) + timedelta(days=1)).replace(hour=0, minute=0, second=0)
    minutes = 0
    while now < reset:
        minutes += 15 if now.astimezone(EASTERN).hour >= AWAKE else 0
        now += timedelta(minutes=15)
    return minutes * PER_HOUR // 60


def due(now: datetime, gap: int) -> bool:
    """The same minutes of every day, so that a restart changes nothing."""
    return (now.hour * 60 + now.minute) % gap == 0
