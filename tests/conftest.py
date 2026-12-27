import pytest

from nba_picks.storage import database


@pytest.fixture
def connection(tmp_path):
    with database.opened(tmp_path / "test.db") as opened:
        yield opened
