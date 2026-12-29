"""When to spend the day's requests: mostly in the last hours before games, and during them.

The paid plan has 5,000 a day and the free one 1,000. Nothing here has to be told which one is
in use: it follows from how many are left.
"""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
AWAKE = 9  # the hour at which the day's requests begin
PER_HOUR = 40  # what prices, injuries and lineups need on average
PLENTY = 3  # with this many times what the day still needs, prices are looked at more often


def between_prices(now: datetime, starts: Iterable[datetime], left: int) -> int:
    """Minutes between two looks at the prices and injuries.

    Bets chosen in the last six hours did best on past prices, so that is when to look most.
    """
    starts = list(starts)
    if not starts:
        return 3  # nothing known yet
    plenty = left >= PLENTY * needed(now)
    coming = [start - now for start in starts if start > now]
    if not coming:
        return 10  # every game has started
    if min(coming) <= timedelta(hours=1):
        return 1 if plenty else 2  # lineups and late injuries are confirmed now
    if min(coming) <= timedelta(hours=6):
        return 2 if plenty else 3
    return 5


def at_night(now: datetime, left: int) -> int:
    """Minutes between two looks at the prices before the day begins.

    Two bets on one player at two sportsbooks need prices of the same moment. Of 2.4 such pairs
    a game in the evening and night before, a look every hour found 1.7, every 15 minutes 2.1.
    """
    return 10 if left >= 2 * needed(now) else 60


def between_scores(now: datetime, left: int, close_finish: bool) -> int:
    """Minutes between two looks at the live scores, which give way if requests run short."""
    if left < needed(now):
        return 5
    return 1 if close_finish or left >= PLENTY * needed(now) else 2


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
