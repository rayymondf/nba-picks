import pytest

from nba_picks.model import tonight
from nba_picks.storage import database

# Tests train on tiny tables. More threads only make them wait for each other, up to ten times
# as long when several tests run at once.
tonight.CORES = 1


@pytest.fixture
def connection(tmp_path):
    with database.opened(tmp_path / "test.db") as opened:
        yield opened
