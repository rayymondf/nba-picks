"""The Odds API feed: Ontario game lines, as a cross-check on PropLine.

One call costs 3 credits (three markets, one group of up to ten books). The
free plan has 500 credits a month, so call it at most five times a day.
"""

import logging
from typing import Any

import httpx

from nba_picks.odds.feed import get_json
from nba_picks.odds.models import GAME_MARKETS, Market, Quote, Side

log = logging.getLogger(__name__)

BOOKS = {
    "betmgm_ca_on": ("betmgm", "ON"),
    "betrivers_ca_on": ("betrivers", "ON"),
    "pinnacle": ("pinnacle", "unknown"),
}


class TheOddsApi:
    name = "the_odds_api"

    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None) -> None:
        self._key = api_key
        self._client = httpx.Client(
            base_url="https://api.the-odds-api.com/v4", timeout=30, transport=transport
        )
        self.last_payload: Any = None

    def quotes(self) -> list[Quote]:
        payload, headers = get_json(
            self._client,
            "/sports/basketball_nba/odds",
            {
                "apiKey": self._key,
                "bookmakers": ",".join(BOOKS),
                "markets": ",".join(GAME_MARKETS),
                "oddsFormat": "american",
            },
        )
        log.info("the_odds_api: %s credits left", headers.get("x-requests-remaining"))
        self.last_payload = payload
        return parse_odds(payload)


def parse_odds(events: list[dict[str, Any]]) -> list[Quote]:
    quotes = []
    for event in events:
        sides = {
            event["home_team"]: Side.HOME,
            event["away_team"]: Side.AWAY,
            "Over": Side.OVER,
            "Under": Side.UNDER,
        }
        for book_row in event["bookmakers"]:
            if book_row["key"] not in BOOKS:
                continue
            book, region = BOOKS[book_row["key"]]
            for market in book_row["markets"]:
                if market["key"] not in GAME_MARKETS:
                    continue
                for outcome in market["outcomes"]:
                    quotes.append(
                        Quote(
                            source=TheOddsApi.name,
                            event_id=event["id"],
                            commence_time=event["commence_time"],
                            home_team=event["home_team"],
                            away_team=event["away_team"],
                            book=book,
                            region=region,
                            market=Market(market["key"]),
                            side=sides[outcome["name"]],
                            line=outcome.get("point"),
                            american=outcome["price"],
                            seen_at=market.get("last_update") or book_row["last_update"],
                        )
                    )
    return quotes
