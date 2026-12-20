"""api/ tests run against the real, migrated database of the test stack (no mocks).

The test stack has already applied the dbmate migrations (schema network) and Django's own,
so pytest-django must not create a separate test database without schema network. Each test
still runs inside a transaction that is rolled back.
"""

from pathlib import Path

import pytest
from django.contrib.auth.models import Group, User
from django.db import connection
from django.test import Client

from accounts.roles import Role

FIXTURES = Path(__file__).resolve().parents[2] / "db" / "fixtures"
PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def django_db_setup() -> None:
    """Use the existing test-stack database as is."""


@pytest.fixture
def fixture_zones(db: None) -> None:
    with connection.cursor() as cursor:
        cursor.execute((FIXTURES / "zones.sql").read_text())


def make_user(username: str, role: Role | None) -> User:
    user = User.objects.create_user(username=username, password=PASSWORD)
    if role is not None:
        user.groups.add(Group.objects.get(name=role))
    return user


def client_for(role: Role | None) -> Client:
    """A client with a session for a fresh user holding `role` (None: a user with no role)."""
    client = Client()
    client.force_login(make_user(f"user-{role or 'none'}", role))
    return client


@pytest.fixture
def fixture_network(fixture_zones: None) -> None:
    """The hand-made network of db/fixtures/network.sql, in Zone ZN-01."""
    with connection.cursor() as cursor:
        cursor.execute((FIXTURES / "network.sql").read_text())


@pytest.fixture
def fixture_isolation(db: None) -> None:
    """The Valve Isolation network of db/fixtures/isolation.sql."""
    with connection.cursor() as cursor:
        cursor.execute((FIXTURES / "isolation.sql").read_text())
