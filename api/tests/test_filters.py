"""GET /api/filters: the filter fields per layer and their options (slices.md § S14)."""

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for


@pytest.mark.usefixtures("fixture_zones")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_reads_the_filter_fields(role: Role) -> None:
    response = client_for(role).get("/api/filters")

    assert response.status_code == 200
    zone = next(f for f in response.json()["customers"] if f["field"] == "zone")
    assert zone["kind"] == "values"
    assert [option["value"] for option in zone["options"]] == ["ZN-01", "ZN-02"]


@pytest.mark.django_db
def test_operable_options_stay_booleans() -> None:
    valves = client_for(Role.VIEWER).get("/api/filters").json()["valves"]

    operable = next(f for f in valves if f["field"] == "operable")
    assert operable["options"] == [{"value": True, "code": True}, {"value": False, "code": False}]


@pytest.mark.django_db
def test_without_a_session_or_role_the_filter_fields_are_refused() -> None:
    assert Client().get("/api/filters").status_code == 401
    assert client_for(None).get("/api/filters").status_code == 403
