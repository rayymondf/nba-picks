import os

# Tests train on tiny tables. More threads only make them wait for each other, up to ten times as
# long when several tests run at once. These are read when the packages below are loaded.
os.environ |= {"OMP_NUM_THREADS": "1", "POLARS_MAX_THREADS": "1"}

import pytest  # noqa: E402

from nba_picks.model import tonight  # noqa: E402
from nba_picks.storage import database  # noqa: E402

tonight.CORES = 1


@pytest.fixture
def connection(tmp_path):
    with database.opened(tmp_path / "test.db") as opened:
        yield opened
