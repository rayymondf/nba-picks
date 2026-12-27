"""Settings, read from environment variables or a local .env file."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    data_dir: Path = Path("data")
    database_url: SecretStr = SecretStr("postgresql://nba:nba@localhost:5432/nba_picks")
    propline_api_key: SecretStr | None = None
    the_odds_api_key: SecretStr | None = None
    first_season: int = 2022
