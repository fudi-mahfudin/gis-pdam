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
    # The test stack publishes the db on TEST_DB_PORT (deploy/compose.test.yaml).
    port = os.environ.get("TEST_DB_PORT", "55432")
    return os.environ.get("TEST_DATABASE_URL", f"postgresql://pdam:pdam-test@localhost:{port}/pdam")


@pytest.fixture
def db(database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.fixture
def fixture_zones_sql() -> str:
    return (FIXTURES / "zones.sql").read_text()


@pytest.fixture
def fixture_zones(db: psycopg.Connection, fixture_zones_sql: str) -> None:
    """The two hand-made Zones in Karawaci (db/fixtures/zones.sql)."""
    db.execute(fixture_zones_sql.encode())


@pytest.fixture
def fixture_network_sql() -> str:
    return (FIXTURES / "network.sql").read_text()


@pytest.fixture
def fixture_network(db: psycopg.Connection, fixture_zones: None, fixture_network_sql: str) -> None:
    """A Source, a Reservoir, a loop with a Valve, two tees, a dead end and a Customer
    (db/fixtures/network.sql)."""
    db.execute(fixture_network_sql.encode())
