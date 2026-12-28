"""Download, build and check the stats tables."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from nba_picks.config import Settings
from nba_picks.stats import early, hoopr, matchups, quality, tables

log = logging.getLogger(__name__)


def refresh_stats(settings: Settings, all_seasons: bool = False) -> dict[int, list[quality.Check]]:
    """Update the current season, or every season. Tables that fail a check are not saved."""
    today = datetime.now(ZoneInfo("America/New_York")).date()
    current = hoopr.current_season(today)
    seasons = list(range(settings.first_season, current + 1))
    if not settings.matchups:
        matchups.remove(settings.data_dir)  # first, so that it works without internet too
    hoopr.update(settings.data_dir, seasons, current)
    results = {}
    for season in seasons:
        built = tables.table_path(settings.data_dir, "player_games", season).exists()
        if built and season != current and not all_seasons:
            continue
        if not all(hoopr.raw_path(settings.data_dir, d, season).exists() for d in hoopr.DATASETS):
            continue
        season_tables = tables.build_season(settings.data_dir, season)
        checks = quality.check_season(season_tables, today)
        results[season] = checks
        failed = [f"{check.name} ({check.detail})" for check in checks if not check.passed]
        if failed:
            log.error("season %s not saved, failed: %s", season, "; ".join(failed))
            continue
        tables.save_season(settings.data_dir, season, season_tables)
        early.tidy(settings.data_dir, season_tables["schedule"])
        days = quality.stale_days(season_tables["schedule"], today)
        if season == current and days > 1:
            log.warning("the newest finished game on file is %s days behind schedule", days)
    if settings.matchups:
        matchups.refresh(settings.data_dir, seasons, current)
    return results
