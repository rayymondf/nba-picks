"""The one shape every odds feed is converted to."""

from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator


class Market(StrEnum):
    MONEYLINE = "h2h"
    SPREAD = "spreads"
    TOTAL = "totals"
    POINTS = "player_points"
    REBOUNDS = "player_rebounds"
    ASSISTS = "player_assists"
    THREES = "player_threes"
    POINTS_REBOUNDS = "player_points_rebounds"
    POINTS_ASSISTS = "player_points_assists"
    REBOUNDS_ASSISTS = "player_rebounds_assists"
    POINTS_REBOUNDS_ASSISTS = "player_points_rebounds_assists"


GAME_MARKETS = [Market.MONEYLINE, Market.SPREAD, Market.TOTAL]
PLAYER_MARKETS = [market for market in Market if market not in GAME_MARKETS]


class Side(StrEnum):
    HOME = "home"
    AWAY = "away"
    OVER = "over"
    UNDER = "under"


class Quote(BaseModel):
    """One price for one side of one bet at one sportsbook."""

    model_config = ConfigDict(frozen=True)

    source: str
    event_id: str
    commence_time: AwareDatetime
    home_team: str
    away_team: str
    book: str
    region: str  # where the price applies: "ON", "NJ", or "unknown"
    market: Market
    side: Side
    player: str = ""  # empty for game markets
    player_id: str | None = None
    line: float | None = None  # None for moneylines
    american: int
    suspended: bool = False
    seen_at: AwareDatetime  # when the feed last saw the book offer this price
    # Not the book's main line: a line moved up or down, or a bet such as "20 or more".
    extra: bool = False

    @field_validator("american")
    @classmethod
    def valid_price(cls, value: int) -> int:
        if -100 < value < 100:
            raise ValueError("American prices are at most -100 or at least 100")
        return value


class InjuryStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    player: str
    player_id: str | None
    team: str
    status: str
    official_status: str | None
    detail: str | None
    status_since: datetime | None


class LineupSpot(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: str | None
    game_date: str
    team: str
    player: str
    player_id: str | None
    role: str
    status: str
