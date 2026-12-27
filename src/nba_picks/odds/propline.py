"""PropLine feed: odds, injuries and lineups. Field names follow its official client."""

import logging
import re
from datetime import datetime, timedelta
from typing import Any

import httpx
from pydantic import ValidationError

from nba_picks.odds.feed import Poll, get_json
from nba_picks.odds.models import (
    GAME_MARKETS,
    PLAYER_MARKETS,
    InjuryStatus,
    LineupSpot,
    Market,
    Quote,
    Side,
)

log = logging.getLogger(__name__)

SPORT = "basketball_nba"
# Where each book's price applies, according to PropLine's documentation.
# FanDuel: "Ontario has the same selection ids and prices as the US site".
BOOK_REGIONS = {
    "fanduel": "ON",
    "draftkings": "unknown",
    "betmgm": "NJ",
    "thescorebet": "ON",
    "betrivers": "unknown",
    "bet99": "unknown",
    "hardrock": "unknown",
    "ballybet": "unknown",
    "tonybet": "unknown",
    # Only for comparison. Pinnacle has the sharpest game lines, and people set the
    # prices on the other two, so both sides of many extra lines are quoted there.
    "pinnacle": "unknown",
    "novig": "unknown",
    "prophetx": "unknown",
}
AT_LEAST = re.compile(r"(\d+)\+")


class PropLine:
    name = "propline"

    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url="https://api.prop-line.com/v1",
            headers={"X-API-Key": api_key},
            timeout=30,
            transport=transport,
        )

    def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        payload, headers = get_json(self._client, f"/sports/{SPORT}/{path}", params or {})
        log.info("propline %s: %s requests left today", path, headers.get("x-daily-remaining"))
        return payload

    def fetch(self) -> Any:
        """Every upcoming game, in one request."""
        return self._get(
            "odds",
            {
                "markets": ",".join([*GAME_MARKETS, *PLAYER_MARKETS]),
                "bookmakers": ",".join(BOOK_REGIONS),
            },
        )

    def parse(self, payload: Any) -> Poll:
        return parse_odds(payload)

    def injuries(self) -> list[InjuryStatus]:
        return [
            InjuryStatus(
                player=row["player_name"],
                player_id=row.get("player_id"),
                team=row.get("team") or "",
                status=row["status_code"],
                official_status=row.get("official_status"),
                detail=row.get("official_reason") or row.get("detail"),
                status_since=row.get("status_since"),
            )
            for row in self._get("injuries")["players"]
        ]

    def lineups(self) -> list[LineupSpot]:
        return [
            LineupSpot(
                event_id=str(game["event_id"]) if game.get("event_id") is not None else None,
                game_date=game["game_date"],
                team=team["team_abbr"],
                player=player["player_name"],
                player_id=player.get("player_id"),
                role=player["role"],
                status=player["status"],
            )
            for game in self._get("lineups")["games"]
            for team in game["teams"]
            for player in team["players"]
        ]


def _side(market: Market, outcome: dict[str, Any], home: str, away: str) -> Side | None:
    name = str(outcome["name"]).strip()
    if market in (Market.MONEYLINE, Market.SPREAD):
        if outcome.get("side") in ("home", "away"):
            return Side(outcome["side"])
        return {home: Side.HOME, away: Side.AWAY}.get(name)
    return {"over": Side.OVER, "under": Side.UNDER}.get(name.lower())


def _milestone(outcome: dict[str, Any]) -> tuple[Side | None, float | None]:
    """ "20+ Points" is the same bet as over 19.5."""
    found = AT_LEAST.match(str(outcome["name"]).strip())
    return (Side.OVER, int(found[1]) - 0.5) if found else (None, None)


def _withdrawn(market: dict[str, Any], outcome: dict[str, Any]) -> bool:
    """Whether the book has stopped offering this selection.

    PropLine keeps sending a bet for a while after a book drops it; then the bet's
    `last_seen_at` falls behind its market's `last_update`.
    """
    if market.get("suspended_at") is not None:
        return True
    seen, updated = outcome.get("last_seen_at"), market.get("last_update")
    if seen is None or updated is None:
        return False
    return _utc(updated) - _utc(seen) > timedelta(minutes=1)


def parse_odds(events: list[dict[str, Any]]) -> Poll:
    """Convert a response to prices, setting aside rows that do not make sense."""
    poll, skipped = Poll(), 0
    for event in events:
        home, away = event["home_team"], event["away_team"]
        for book in event["bookmakers"]:
            if book["key"] not in BOOK_REGIONS or book.get("pregame_only"):
                continue
            for market_row in book["markets"]:
                kind = market_row.get("line_type") or "main"
                if (
                    market_row["key"] not in set(Market)
                    or market_row.get("period")
                    or market_row.get("team")
                    # Game lines are only shown, never recommended, so the main ones are enough.
                    or (kind != "main" and market_row["key"] in GAME_MARKETS)
                ):
                    continue
                market = Market(market_row["key"])
                for outcome in market_row["outcomes"]:
                    side, line = _side(market, outcome, home, away), outcome.get("point")
                    if kind == "milestone":
                        side, line = _milestone(outcome)
                    player = (outcome.get("description") or "") if market in PLAYER_MARKETS else ""
                    needs_line = market is not Market.MONEYLINE
                    seen = outcome.get("last_seen_at") or market_row.get("last_update")
                    if (
                        side is None
                        or (needs_line and line is None)
                        or (market in PLAYER_MARKETS and not player)
                        or seen is None
                    ):
                        skipped += 1
                        poll.unreadable.add((str(event["id"]), book["key"], market))
                        continue
                    try:
                        quote = Quote(
                            source=PropLine.name,
                            event_id=str(event["id"]),
                            commence_time=_utc(event["commence_time"]),
                            home_team=home,
                            away_team=away,
                            book=book["key"],
                            region=BOOK_REGIONS[book["key"]],
                            market=market,
                            side=side,
                            player=player,
                            player_id=outcome.get("player_id"),
                            line=line if needs_line else None,
                            american=outcome["price"],
                            suspended=_withdrawn(market_row, outcome),
                            seen_at=_utc(seen),
                            extra=kind != "main",
                        )
                    except ValidationError:
                        skipped += 1
                        poll.unreadable.add((str(event["id"]), book["key"], market))
                        continue
                    poll.quotes.append(quote)
    if skipped:
        log.warning("propline: skipped %s rows that could not be read", skipped)
    return poll


def _utc(value: str) -> datetime:
    """PropLine times are UTC; some leave the zone off."""
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else datetime.fromisoformat(value + "+00:00")
