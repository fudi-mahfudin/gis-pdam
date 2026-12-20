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


@pytest.fixture
def fixture_isolation(db: psycopg.Connection) -> None:
    """A loop of Valves, a dead-end branch past an inoperable Valve, a normally closed Valve
    and a Reservoir between the Source and the network (db/fixtures/isolation.sql)."""
    db.execute((FIXTURES / "isolation.sql").read_text().encode())


@pytest.fixture(scope="session")
def karawaci(database_url: str) -> Iterator[psycopg.Connection]:
    """The Karawaci dataset, loaded by `just test-db-api` into database `karawaci` of the test
    stack when a Karawaci GeoPackage is present; the tests using it skip otherwise. Read-only."""
    url = os.environ.get("TEST_KARAWACI_DATABASE_URL", database_url.rsplit("/", 1)[0] + "/karawaci")
    try:
        conn = psycopg.connect(url, autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("no Karawaci database: run `just fetch-data` (or set PDAM_KARAWACI_GPKG)")
    with conn:
        row = conn.execute("SELECT count(*) FROM network.pipes").fetchone()
        if row is None or row[0] == 0:
            pytest.skip("the Karawaci database is empty")
        yield conn
