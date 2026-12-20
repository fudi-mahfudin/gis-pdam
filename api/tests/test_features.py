"""GET /api/{layer}/{id}: one feature with its derived values, for every role (S6)."""

import pytest
from django.db import connection

from accounts.roles import Role
from tests.conftest import client_for


def feature_id(table: str, legacy_code: str) -> int:
    """The id of a fixture feature (db/fixtures/network.sql names them by Legacy Code)."""
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id FROM network.{table} WHERE legacy_code = %s", [legacy_code])
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


@pytest.mark.usefixtures("fixture_network")
def test_a_selected_customer_has_its_name_address_pipe_and_zone() -> None:
    customer = feature_id("customers", "FIX-C1")

    response = client_for(Role.VIEWER).get(f"/api/customers/{customer}")

    assert response.status_code == 200
    body = response.json()
    assert body["nomor_sambungan"] == "KRW-01-000001"
    assert body["name"] == "Budi Santoso"
    assert body["address"] == "Jl. Fixture No. 1"
    assert body["customer_status"] == "Active"
    assert body["golongan_tarif"]["code"] == "R2"
    assert body["pipe"]["id"] == feature_id("pipes", "FIX-P-J3-J5")
    assert body["zone"]["code"] == "ZN-01"


@pytest.mark.usefixtures("fixture_network")
def test_a_selected_pipe_has_its_length_end_nodes_and_customer_count() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    body = client_for(Role.VIEWER).get(f"/api/pipes/{pipe}").json()

    assert body["pipe_class"] == "Distribution"
    assert body["distribution_order"] == "Tertiary"
    assert body["nominal_diameter_mm"] == 100
    assert body["length_m"] == pytest.approx(100, abs=0.01)
    assert body["start_node"]["id"] == feature_id("nodes", "FIX-J3")
    assert body["end_node"]["id"] == feature_id("nodes", "FIX-J5")
    assert body["start_node"]["asset_code"].startswith("JCT-")
    assert body["customer_count"] == 1
    assert body["zone"]["code"] == "ZN-01"
    assert body["geometry"]["type"] == "LineString"


@pytest.mark.usefixtures("fixture_network")
def test_a_selected_valve_has_its_type_attributes_and_connected_pipes() -> None:
    valve = feature_id("nodes", "FIX-V1")

    body = client_for(Role.VIEWER).get(f"/api/nodes/{valve}").json()

    assert body["node_type"] == "Valve"
    assert (body["valve_kind"], body["normal_position"], body["operable"]) == ("Gate", "Open", True)
    connected = {pipe["id"] for pipe in body["connected_pipes"]}
    assert connected == {feature_id("pipes", "FIX-P-J1-V1"), feature_id("pipes", "FIX-P-V1-J2")}


@pytest.mark.usefixtures("fixture_network")
def test_a_selected_zone_has_its_code_name_and_supply_zone() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT id FROM network.zones WHERE code = 'ZN-01'")
        row = cursor.fetchone()
    assert row is not None

    body = client_for(Role.VIEWER).get(f"/api/zones/{row[0]}").json()

    assert body["code"] == "ZN-01"
    assert "supply_zone" in body


@pytest.mark.django_db
@pytest.mark.parametrize("layer", ["pipes", "nodes", "customers", "zones"])
def test_an_unknown_feature_is_404(layer: str) -> None:
    assert client_for(Role.VIEWER).get(f"/api/{layer}/999999999").status_code == 404


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_reads_a_feature(role: Role) -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    assert client_for(role).get(f"/api/pipes/{pipe}").status_code == 200


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("path", ["/api/pipes/1", "/api/pipes/1/history"])
def test_a_feature_needs_a_session(path: str) -> None:
    from django.test import Client

    assert Client().get(path).status_code == 401
    assert client_for(None).get(path).status_code == 403
