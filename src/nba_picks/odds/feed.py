"""Shared pieces for odds feeds."""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from nba_picks.odds.models import Quote

log = logging.getLogger(__name__)


class FeedError(RuntimeError):
    """A feed could not be read. The message never contains the API key."""


@dataclass
class Poll:
    """The prices in one reply."""

    quotes: list[Quote] = field(default_factory=list)
    # (event, book, market) groups with rows that could not be read. A bet missing
    # from one of these may still be on offer, so it must not be called withdrawn.
    unreadable: set[tuple[str, str, str]] = field(default_factory=set)


class OddsFeed(Protocol):
    name: str

    def fetch(self) -> Any: ...

    def parse(self, payload: Any) -> Poll: ...


def get_json(
    client: httpx.Client, path: str, params: dict[str, str], attempts: int = 3
) -> tuple[Any, httpx.Headers]:
    """GET with retries for rate limits, server errors and dropped connections."""
    problem = "no attempt made"
    for attempt in range(attempts):
        if attempt:
            time.sleep(2**attempt)
        try:
            response = client.get(path, params=params)
        except httpx.TransportError as error:
            problem = type(error).__name__
            continue
        if response.is_success:
            return response.json(), response.headers
        problem = f"HTTP {response.status_code}"
        retry_after = response.headers.get("retry-after", "0")
        # A long wait means the daily limit is used up, so retrying now is pointless.
        too_long = retry_after.isdigit() and int(retry_after) > 60
        if response.status_code not in {429, 500, 502, 503, 504} or too_long:
            break
    raise FeedError(f"{path}: {problem}")
