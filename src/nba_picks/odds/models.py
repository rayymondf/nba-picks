"""The one shape every odds feed is converted to."""

from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator


class Market(StrEnum):
    MONEYLINE = "h2h"
    SPREAD = "spreads"
    TOTAL = "totals"
    HOME_TOTAL = "home_total"
    AWAY_TOTAL = "away_total"
    POINTS = "player_points"
    REBOUNDS = "player_rebounds"
    ASSISTS = "player_assists"
    THREES = "player_threes"
    POINTS_REBOUNDS = "player_points_rebounds"
    POINTS_ASSISTS = "player_points_assists"
    REBOUNDS_ASSISTS = "player_rebounds_assists"
    POINTS_REBOUNDS_ASSISTS = "player_points_rebounds_assists"
    STEALS = "player_steals"
    BLOCKS = "player_blocks"
    TURNOVERS = "player_turnovers"
    STEALS_BLOCKS = "player_blocks_steals"
    DOUBLE_DOUBLE = "player_double_double"
    TRIPLE_DOUBLE = "player_triple_double"


# The game lines both feeds are asked for. PropLine sends team totals along with totals.
GAME_MARKETS = [Market.MONEYLINE, Market.SPREAD, Market.TOTAL]
TEAM_TOTALS = [Market.HOME_TOTAL, Market.AWAY_TOTAL]
POINT_TOTALS = [Market.TOTAL, *TEAM_TOTALS]
PLAYER_MARKETS = [market for market in Market if market.value.startswith("player_")]
# A yes or no question. Kept as over or under half of one.
YES_OR_NO = [Market.DOUBLE_DOUBLE, Market.TRIPLE_DOUBLE]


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
