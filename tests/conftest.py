import os

import psycopg
import pytest

from nba_picks.storage import database


@pytest.fixture
def connection():
    """An empty database schema, dropped after the test."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS test_nba_picks CASCADE")
        conn.execute("CREATE SCHEMA test_nba_picks")
        conn.execute("SET search_path TO test_nba_picks")
        database.create_schema(conn)
        yield conn
        conn.execute("DROP SCHEMA test_nba_picks CASCADE")
