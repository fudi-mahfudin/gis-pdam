"""Fixtures for the db/ suite: a real PostGIS with the dbmate migrations applied.

Each test runs in a transaction that is rolled back, so fixtures never leak between tests.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

FIXTURES = Path(__file__).parent.parent / "fixtures"
DEFAULT_URL = "postgresql://pdam:pdam-test@localhost:55432/pdam"


@pytest.fixture(scope="session")
def database_url() -> str:
    return os.environ.get("TEST_DATABASE_URL", DEFAULT_URL)


@pytest.fixture
def db(database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.fixture
def fixture_zones(db: psycopg.Connection) -> None:
    """The two hand-made Zones in Karawaci (db/fixtures/zones.sql)."""
    db.execute((FIXTURES / "zones.sql").read_text())
