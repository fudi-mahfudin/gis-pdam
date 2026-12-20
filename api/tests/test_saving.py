"""S8 editing: save (PATCH), move and delete Pipes and Nodes, and Place Hydrant (US-12, US-13)."""

from typing import Any

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_editing import lon_lat, post
from tests.test_features import feature_id


def patch(client: Client, path: str, body: dict[str, Any]) -> Any:
    return client.patch(path, body, content_type="application/json")


@pytest.mark.usefixtures("loaded_network")
def test_saving_a_pipe_returns_its_change_set_and_names_the_editor_in_history() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = patch(
        client_for(Role.EDITOR),
        f"/api/pipes/{pipe}",
        {"version": 1, "attributes": {"material": "HDPE", "notes": None}},
    )

    assert response.status_code == 200, response.content
    change_set = response.json()
    assert change_set["feature"] == {"layer": "pipes", "id": pipe}
    assert change_set["updated"]["pipes"][0]["properties"]["version"] == 2
    [entry, *_] = client_for(Role.VIEWER).get(f"/api/pipes/{pipe}/history").json()
    assert (entry["actor"], entry["operation"]) == ("user-editor", "edit")
    assert {"field": "material", "old": "PVC", "new": "HDPE"} in entry["changes"]


@pytest.mark.usefixtures("fixture_network")
def test_a_save_after_another_editor_s_is_409_stale_version() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")
    body = {"version": 1, "attributes": {"material": "HDPE"}}
    assert patch(client_for(Role.EDITOR), f"/api/pipes/{pipe}", body).status_code == 200

    response = patch(client_for(Role.ADMIN), f"/api/pipes/{pipe}", body)

    assert response.status_code == 409
    assert response.json()["rule"] == "STALE_VERSION"
    assert response.json()["feature_ids"] == [pipe]


@pytest.mark.usefixtures("fixture_network")
def test_moving_a_node_moves_its_pipe_ends() -> None:
    j3 = feature_id("nodes", "FIX-J3")

    response = patch(
        client_for(Role.EDITOR), f"/api/nodes/{j3}", {"version": 1, "point": lon_lat(110, 305)}
    )

    assert response.status_code == 200, response.content
    change_set = response.json()
    assert len(change_set["updated"]["pipes"]) == 3
    assert change_set["updated"]["nodes"][0]["properties"]["version"] == 2


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_pipe_with_customers_is_422() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = client_for(Role.EDITOR).delete(f"/api/pipes/{pipe}?version=1")

    assert response.status_code == 422
    assert response.json()["rule"] == "PIPE_HAS_CUSTOMERS"


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_pipe_returns_the_change_set() -> None:
    pipe = feature_id("pipes", "FIX-P-J4-J1")

    response = client_for(Role.EDITOR).delete(f"/api/pipes/{pipe}?version=1")

    assert response.status_code == 200, response.content
    assert response.json()["deleted"]["pipes"] == [pipe]


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_valve_between_matching_pipes_merges_them() -> None:
    valve = feature_id("nodes", "FIX-V1")

    response = client_for(Role.ADMIN).delete(f"/api/nodes/{valve}?version=1")

    assert response.status_code == 200, response.content
    change_set = response.json()
    assert change_set["deleted"]["nodes"] == [valve]
    assert len(change_set["deleted"]["pipes"]) == 1
    assert change_set["feature"]["layer"] == "pipes"


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_tee_is_422_node_has_pipes() -> None:
    j3 = feature_id("nodes", "FIX-J3")

    response = client_for(Role.EDITOR).delete(f"/api/nodes/{j3}?version=1")

    assert response.status_code == 422
    assert response.json()["rule"] == "NODE_HAS_PIPES"


@pytest.mark.usefixtures("fixture_network")
def test_a_hydrant_replaces_the_dead_end_junction() -> None:
    j5 = feature_id("nodes", "FIX-J5")
    body = {"version": 1, "node": {"asset_status": "In Service", "diameter_mm": 100}}

    response = post(client_for(Role.EDITOR), f"/api/nodes/{j5}/place-hydrant", body)

    assert response.status_code == 200, response.content
    change_set = response.json()
    [hydrant] = change_set["created"]["nodes"]
    assert hydrant["properties"]["node_type"] == "Hydrant"
    assert change_set["deleted"]["nodes"] == [j5]


@pytest.mark.django_db
def test_without_a_session_saving_and_deleting_are_401() -> None:
    client = Client()

    assert patch(client, "/api/pipes/1", {"version": 1}).status_code == 401
    assert client.delete("/api/nodes/1?version=1").status_code == 401
