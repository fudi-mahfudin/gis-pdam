"""Fixtures for the db/ suite: a real PostGIS with the dbmate migrations applied.

Each test runs in a transaction that is rolled back, so fixtures never leak between tests.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="session")
def database_url() -> str:
    """The test stack's db; TEST_DB_PORT is the port compose.test.yaml publishes it on."""
    port = os.environ.get("TEST_DB_PORT", "55432")
    default = f"postgresql://pdam:pdam-test@localhost:{port}/pdam"
    return os.environ.get("TEST_DATABASE_URL", default)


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
