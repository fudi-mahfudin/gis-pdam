"""POST /api/analysis/trace: Upstream and Downstream for every role (S11, US-21)."""

from typing import Any

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_isolation import fixture_id


def trace(client: Client, body: object) -> tuple[int, Any]:
    response = client.post("/api/analysis/trace", body, content_type="application/json")
    return response.status_code, response.json()


@pytest.mark.usefixtures("fixture_isolation")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_traces_upstream_from_a_node(role: Role) -> None:
    v6 = fixture_id("nodes", "ISO-V6")

    status, body = trace(
        client_for(role), {"feature": {"layer": "nodes", "id": v6}, "direction": "upstream"}
    )

    assert status == 200
    assert body["feature"] == {"layer": "nodes", "id": v6}
    assert body["direction"] == "upstream"
    assert body["nodes"][0]["id"] == fixture_id("nodes", "ISO-SRC")
    assert body["nodes"][-1]["id"] == v6
    assert len(body["pipes"]) == 7


@pytest.mark.usefixtures("fixture_isolation")
def test_downstream_of_a_pipe_lists_what_loses_supply() -> None:
    feed = fixture_id("pipes", "ISO-P-J2-J6")

    _, body = trace(
        client_for(Role.VIEWER),
        {"feature": {"layer": "pipes", "id": feed}, "direction": "downstream"},
    )

    assert {p["id"] for p in body["pipes"]} == {
        fixture_id("pipes", f"ISO-P-{name}") for name in ["J6-V6", "V6-J7", "J7-V7", "V7-J8"]
    }


@pytest.mark.django_db
def test_an_unknown_feature_is_rejected_with_its_rule_code() -> None:
    body = {"feature": {"layer": "pipes", "id": 999999999}, "direction": "downstream"}

    status, response = trace(client_for(Role.VIEWER), body)

    assert status == 422
    assert response["rule"] == "FEATURE_NOT_FOUND"


@pytest.mark.django_db
def test_a_layer_or_direction_outside_the_choices_is_rejected() -> None:
    client = client_for(Role.VIEWER)
    for body in (
        {"feature": {"layer": "zones", "id": 1}, "direction": "upstream"},
        {"feature": {"layer": "pipes", "id": 1}, "direction": "sideways"},
    ):
        assert trace(client, body)[0] == 422


@pytest.mark.django_db
def test_trace_needs_a_session_and_a_role() -> None:
    body = {"feature": {"layer": "pipes", "id": 1}, "direction": "upstream"}
    assert trace(Client(), body)[0] == 401
    assert trace(client_for(None), body)[0] == 403
