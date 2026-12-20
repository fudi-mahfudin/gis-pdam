"""POST /api/validation: the Validation Report for Editors and Admins (S12, US-18)."""

from typing import Any

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for


def validate(client: Client) -> tuple[int, Any]:
    response = client.post("/api/validation")
    return response.status_code, response.json()


@pytest.fixture
def orphan_hydrant(fixture_network: None) -> str:
    """The fixture network with one Hydrant that has no Pipes; its Asset Code."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO network.nodes (node_type, asset_status, geom)"
            " SELECT 'Hydrant', 'In Service', st_translate(geom, 20, 20)"
            " FROM network.nodes WHERE legacy_code = 'FIX-J1' RETURNING asset_code"
        )
        row = cursor.fetchone()
    assert row is not None
    return str(row[0])


@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
def test_editors_and_admins_run_the_validation_report(role: Role, orphan_hydrant: str) -> None:
    status, body = validate(client_for(role))

    assert status == 200
    # The fixture network's degree-2 Junctions J2 and J4 are mergeable findings too.
    assert [f["check_code"] for f in body].count("MERGEABLE_JUNCTION") == 2
    [finding] = [f for f in body if f["check_code"] == "NODE_WITHOUT_PIPES"]
    assert finding["check_code"] == "NODE_WITHOUT_PIPES"
    assert finding["severity"] == "Warning"
    assert finding["message"] == "Hydrant with no Pipes"
    assert finding["feature"]["layer"] == "nodes"
    assert finding["feature"]["code"] == orphan_hydrant
    assert len(finding["feature"]["bbox"]) == 4


@pytest.mark.django_db
def test_a_viewer_cannot_run_validation() -> None:
    assert validate(client_for(Role.VIEWER))[0] == 403


@pytest.mark.django_db
def test_validation_needs_a_session_and_a_role() -> None:
    assert validate(Client())[0] == 401
    assert validate(client_for(None))[0] == 403
