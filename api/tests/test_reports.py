"""GET /api/reports/{name}: the four reports over a whitelisted registry (slices.md § S15)."""

import json

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_runs_a_report(role: Role) -> None:
    response = client_for(role).get("/api/reports/pipe_length", {"group_by": "material"})

    assert response.status_code == 200
    body = response.json()
    assert body["columns"] == ["material", "length_km"]
    assert {row["material"] for row in body["rows"]} == {"DCIP", "PVC"}
    assert body["total"]["length_km"] == pytest.approx(0.7)


@pytest.mark.usefixtures("fixture_network")
def test_filters_and_a_zone_scope_reach_the_report() -> None:
    filters = {"customers": {"customer_status": ["Disconnected"]}}
    params: dict[str, str | int] = {"filters": json.dumps(filters), "zone_id": 999999}

    response = client_for(Role.VIEWER).get("/api/reports/zone_summary", params)

    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert response.json()["filters"] == filters


@pytest.mark.django_db
def test_an_unknown_report_is_422() -> None:
    response = client_for(Role.VIEWER).get("/api/reports/drop_table")

    assert response.status_code == 422


@pytest.mark.django_db
def test_a_group_by_not_in_the_registry_is_422_with_its_rule_code() -> None:
    response = client_for(Role.VIEWER).get(
        "/api/reports/pipe_length", {"group_by": "customer_status"}
    )

    assert response.status_code == 422
    assert response.json()["rule"] == "INVALID_GROUP_BY"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {"group_by": "material", "order_by": "length_km"},
        {"group_by": "material", "filters": "{not json"},
        {"group_by": "material", "zone_id": "ZN-01"},
    ],
)
def test_an_unknown_or_malformed_param_is_422(params: dict[str, str]) -> None:
    response = client_for(Role.VIEWER).get("/api/reports/pipe_length", params)

    assert response.status_code == 422


@pytest.mark.django_db
def test_a_malformed_filter_spec_is_422_invalid_filter() -> None:
    filters = json.dumps({"pipes": {"colour": ["red"]}})

    response = client_for(Role.VIEWER).get(
        "/api/reports/pipe_length", {"group_by": "material", "filters": filters}
    )

    assert response.status_code == 422
    assert response.json()["rule"] == "INVALID_FILTER"


@pytest.mark.django_db
@pytest.mark.parametrize("role", list(Role))
def test_every_role_reads_the_report_catalogue(role: Role) -> None:
    response = client_for(role).get("/api/reports")

    assert response.status_code == 200
    reports = {report["name"]: report for report in response.json()}
    assert list(reports) == ["pipe_length", "customer_count", "asset_count", "zone_summary"]
    assert "installation_decade" in reports["pipe_length"]["group_by"]
    assert (reports["pipe_length"]["min_group_by"], reports["pipe_length"]["max_group_by"]) == (
        1,
        2,
    )
    assert reports["zone_summary"]["group_by"] == []


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/api/reports", "/api/reports/zone_summary"])
def test_without_a_session_or_role_reports_are_refused(path: str) -> None:
    assert Client().get(path).status_code == 401
    assert client_for(None).get(path).status_code == 403
