"""export_log in /admin/: read-only, and only Admins see it (slices.md § S16, US-29)."""

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for

CHANGELIST = "/admin/network/exportlog/"


@pytest.fixture
def logged_export(db: None) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO network.export_log (actor, kind, layers, format, scope, row_counts)"
            " VALUES ('budi', 'header', '{customers}', 'gpkg', '{\"scope\": \"whole\"}',"
            " '{\"customers\": 3}') RETURNING id"
        )
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


def test_an_admin_sees_who_exported_what(logged_export: int) -> None:
    client = client_for(Role.ADMIN)

    listed = client.get(CHANGELIST)
    shown = client.get(f"{CHANGELIST}{logged_export}/change/")

    assert listed.status_code == 200
    assert "budi" in listed.text
    assert shown.status_code == 200


@pytest.mark.parametrize("role", [Role.EDITOR, Role.VIEWER])
def test_non_admins_cannot_see_it(logged_export: int, role: Role) -> None:
    client = client_for(role)

    assert client.get(CHANGELIST).status_code == 403
    assert client.get(f"{CHANGELIST}{logged_export}/change/").status_code == 403


def test_without_a_session_admin_sends_to_its_login_page(logged_export: int) -> None:
    assert Client().get(CHANGELIST).status_code == 302


def test_it_is_read_only_even_for_an_admin(logged_export: int) -> None:
    client = client_for(Role.ADMIN)

    assert client.get(f"{CHANGELIST}add/").status_code == 403
    assert client.get(f"{CHANGELIST}{logged_export}/delete/").status_code == 403
    client.post(f"{CHANGELIST}{logged_export}/change/", {"actor": "someone-else"})
    with connection.cursor() as cursor:
        cursor.execute("SELECT actor FROM network.export_log WHERE id = %s", [logged_export])
        assert cursor.fetchone() == ("budi",)
