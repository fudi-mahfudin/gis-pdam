"""S9 Customers: add, save, move, Reassign, delete, and the nearest eligible Pipe (US-13)."""

from typing import Any

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_editing import lon_lat, post
from tests.test_features import feature_id
from tests.test_saving import patch


def new_customer(nomor: str, pipe: int, x: float, y: float) -> dict[str, Any]:
    return {
        "attributes": {
            "nomor_sambungan": nomor,
            "customer_status": "Active",
            "pipe_id": pipe,
            "golongan_tarif": "R2",
        },
        "point": lon_lat(x, y),
    }


@pytest.mark.usefixtures("loaded_network")
def test_adding_a_customer_returns_it_and_history_names_the_editor() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = post(
        client_for(Role.EDITOR), "/api/customers", new_customer("KRW-01-000099", pipe, 120, 296)
    )

    assert response.status_code == 200, response.content
    [created] = response.json()["created"]["customers"]
    assert created["properties"]["pipe_id"] == pipe
    [entry] = client_for(Role.VIEWER).get(f"/api/customers/{created['id']}/history").json()
    assert (entry["actor"], entry["operation"]) == ("user-editor", "create-customer")


@pytest.mark.usefixtures("fixture_network")
def test_a_taken_nomor_sambungan_is_422() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = post(
        client_for(Role.EDITOR), "/api/customers", new_customer("KRW-01-000001", pipe, 120, 296)
    )

    assert response.status_code == 422
    assert response.json()["rule"] == "NOMOR_SAMBUNGAN_TAKEN"


@pytest.mark.usefixtures("fixture_network")
def test_the_nearest_eligible_pipe_of_a_point() -> None:
    lon, lat = lon_lat(150, 305)

    response = client_for(Role.EDITOR).get(
        "/api/customers/nearest-pipe", {"lon": str(lon), "lat": str(lat)}
    )

    assert response.status_code == 200, response.content
    body = response.json()
    assert body["pipe_id"] == feature_id("pipes", "FIX-P-J3-J5")
    assert round(body["distance_m"]) == 5


@pytest.mark.usefixtures("fixture_network")
def test_moving_a_customer_keeps_its_pipe_then_reassign_changes_it() -> None:
    customer = feature_id("customers", "FIX-C1")
    editor = client_for(Role.EDITOR)

    moved = patch(editor, f"/api/customers/{customer}", {"version": 1, "point": lon_lat(95, 250)})
    assert moved.status_code == 200, moved.content
    assert moved.json()["updated"]["customers"][0]["properties"]["pipe_id"] == feature_id(
        "pipes", "FIX-P-J3-J5"
    )
    lon, lat = lon_lat(95, 250)
    nearest = editor.get("/api/customers/nearest-pipe", {"lon": str(lon), "lat": str(lat)})
    reassigned = patch(
        editor,
        f"/api/customers/{customer}",
        {"version": 2, "attributes": {"pipe_id": nearest.json()["pipe_id"]}},
    )

    assert reassigned.status_code == 200, reassigned.content
    [updated] = reassigned.json()["updated"]["customers"]
    assert updated["properties"]["pipe_id"] == feature_id("pipes", "FIX-P-J2-J3")


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_customer_returns_the_change_set() -> None:
    customer = feature_id("customers", "FIX-C1")

    response = client_for(Role.EDITOR).delete(f"/api/customers/{customer}?version=1")

    assert response.status_code == 200, response.content
    assert response.json()["deleted"]["customers"] == [customer]


@pytest.mark.usefixtures("fixture_network")
def test_editors_get_the_customers_in_a_bbox() -> None:
    west, south = lon_lat(140, 300)
    east, north = lon_lat(160, 310)

    bbox = f"{west},{south},{east},{north}"

    response = client_for(Role.EDITOR).get("/api/customers", {"bbox": bbox})

    assert response.status_code == 200
    assert [f["id"] for f in response.json()["features"]] == [feature_id("customers", "FIX-C1")]


@pytest.mark.usefixtures("fixture_network")
def test_every_role_lists_the_customers_on_a_pipe() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = client_for(Role.VIEWER).get(f"/api/pipes/{pipe}/customers")

    assert response.status_code == 200
    [customer] = response.json()
    assert (customer["nomor_sambungan"], customer["golongan_tarif"]) == ("KRW-01-000001", "R2")


@pytest.mark.django_db
def test_customer_reads_need_a_session() -> None:
    assert Client().get("/api/pipes/1/customers").status_code == 401
    assert Client().get("/api/customers/nearest-pipe", {"lon": 0, "lat": 0}).status_code == 401


@pytest.mark.django_db
def test_viewers_get_no_nearest_pipe() -> None:
    response = client_for(Role.VIEWER).get("/api/customers/nearest-pipe", {"lon": 0, "lat": 0})

    assert response.status_code == 403
