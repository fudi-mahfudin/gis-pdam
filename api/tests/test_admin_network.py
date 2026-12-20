"""S6: Admins edit Zone and Golongan Tarif attributes in /admin/; nobody else writes there."""

import re

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from endpoints.api import api
from tests.conftest import FIXTURES, client_for, make_user

UNSAFE = {"post", "put", "patch", "delete"}


def zone_id(code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT id FROM network.zones WHERE code = %s", [code])
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


def golongan_tarif(code: str) -> tuple[int, str]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT id, name FROM network.golongan_tarif WHERE code = %s", [code])
        row = cursor.fetchone()
    assert row is not None
    return int(row[0]), str(row[1])


@pytest.fixture
def loaded_zones(db: None) -> None:
    """The fixture Zones as a Load writes them: no audit row yet in this test's transaction, so
    the Admin's write is the one that labels it (one audit_tx per transaction)."""
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE network_loader")
        cursor.execute("SELECT set_config('app.skip_audit', 'on', true)")
        cursor.execute((FIXTURES / "zones.sql").read_text())
        cursor.execute("SELECT set_config('app.skip_audit', '', true)")
        cursor.execute("RESET ROLE")


def admin_client() -> Client:
    client = Client()
    client.force_login(make_user("kepala", Role.ADMIN))
    return client


@pytest.mark.django_db
def test_the_admin_group_reaches_admin() -> None:
    response = admin_client().get("/admin/")

    assert response.status_code == 200


@pytest.mark.usefixtures("loaded_zones")
def test_an_admin_renames_a_zone_and_its_history_shows_it() -> None:
    zone = zone_id("ZN-01")
    client = admin_client()

    response = client.post(
        f"/admin/network/zone/{zone}/change/",
        {"code": "ZN-01", "name": "Karawaci Baru", "supply_zone": "Zona 2"},
    )

    assert response.status_code == 302, response.content
    newest = client.get(f"/api/zones/{zone}/history").json()[0]
    assert newest["actor"] == "kepala"
    assert newest["operation"] == "admin"
    assert {"field": "name", "old": "Karawaci", "new": "Karawaci Baru"} in newest["changes"]


@pytest.mark.django_db
def test_an_admin_edits_a_golongan_tarif_as_themselves() -> None:
    tarif, _ = golongan_tarif("R2")

    response = admin_client().post(
        f"/admin/network/golongantarif/{tarif}/change/",
        {"code": "R2", "name": "Rumah Tangga 2", "kelompok": "II"},
    )

    assert response.status_code == 302, response.content
    assert golongan_tarif("R2") == (tarif, "Rumah Tangga 2")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT al.actor, tx.operation FROM network.audit_log AS al"
            " JOIN network.audit_tx AS tx USING (txid)"
            " WHERE al.table_name = 'golongan_tarif' AND al.feature_id = %s",
            [tarif],
        )
        assert cursor.fetchall() == [("kepala", "admin")]


@pytest.mark.django_db
def test_an_admin_adds_a_golongan_tarif() -> None:
    response = admin_client().post(
        "/admin/network/golongantarif/add/", {"code": "R6", "name": "Rumah Mewah", "kelompok": "II"}
    )

    assert response.status_code == 302, response.content
    assert golongan_tarif("R6")[1] == "Rumah Mewah"


@pytest.mark.usefixtures("fixture_zones")
@pytest.mark.parametrize("role", [Role.EDITOR, Role.VIEWER])
def test_only_admins_write_in_admin(role: Role) -> None:
    zone = zone_id("ZN-01")

    response = client_for(role).post(
        f"/admin/network/zone/{zone}/change/",
        {"code": "ZN-01", "name": "Hijacked", "supply_zone": ""},
    )

    assert response.status_code == 403
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM network.zones WHERE id = %s", [zone])
        assert cursor.fetchone() == ("Karawaci",)


def write_routes() -> list[tuple[str, str]]:
    """Every unsafe /api operation except signing in and out, from the OpenAPI document.

    Analysis and Export are POSTs that write no network data and are open to every role
    (architecture.md § API).
    """
    schema = api.get_openapi_schema()
    return [
        (method, path)
        for path, operations in schema["paths"].items()
        for method, operation in operations.items()
        if method in UNSAFE and not {"auth", "analysis", "export"} & set(operation.get("tags", []))
    ]


@pytest.mark.django_db
def test_viewers_get_403_on_every_write_route() -> None:
    """S6 has no /api writes yet; each one later slices add is checked here automatically."""
    client = client_for(Role.VIEWER)

    for method, path in write_routes():
        concrete = re.sub(r"\{[^}]+\}", "1", path)  # any id: the role is checked first
        response = getattr(client, method)(concrete, content_type="application/json")
        assert response.status_code == 403, f"{method.upper()} {path}"
