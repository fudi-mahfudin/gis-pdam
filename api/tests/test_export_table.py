"""POST /api/export/table: a dock table as XLSX, logged (slices.md § S16, US-22/26/28)."""

import io
from typing import Any

import pytest
from django.test import Client
from openpyxl import load_workbook

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_export import last_log, log_count
from tests.test_isolation import fixture_id, isolate


def export_table(client: Client, body: dict[str, Any]) -> Any:
    return client.post("/api/export/table", body, content_type="application/json")


def sheets(response: Any) -> dict[str, list[tuple[Any, ...]]]:
    assert response.status_code == 200, response.content
    book = load_workbook(io.BytesIO(b"".join(response.streaming_content)), read_only=True)
    return {name: list(book[name].values) for name in book.sheetnames}


def summary(rows: list[tuple[Any, ...]]) -> dict[str, Any]:
    return {str(item): value for item, value in rows[1:]}


@pytest.mark.usefixtures("fixture_isolation")
def test_the_isolation_export_has_four_sheets_matching_the_on_screen_counts() -> None:
    client = client_for(Role.VIEWER)
    broken = fixture_id("pipes", "ISO-P-V1-J2")
    v6 = fixture_id("nodes", "ISO-V6")
    body = {"pipe_id": broken, "failed_valve_ids": [v6]}
    _, shown = isolate(client, body)

    book = sheets(export_table(client, {"table": "isolation", **body}))

    assert list(book) == ["Summary", "Valves to close", "Affected Customers", "Pipes"]
    facts = summary(book["Summary"])
    assert facts["actor"] == "user-viewer"
    (start,) = (p["asset_code"] for p in shown["isolated_pipes"] if p["id"] == broken)
    assert facts["starting_pipe"] == start
    assert facts["failed_valves"] == ",".join(v["asset_code"] for v in shown["failed_valves"])
    assert facts["time"]
    assert facts["valves_to_close"] == len(shown["valves"]) == len(book["Valves to close"]) - 1
    assert facts["customers_affected"] == len(shown["customers"])
    assert len(book["Affected Customers"]) - 1 == len(shown["customers"])
    assert facts["pipes_isolated"] == len(shown["isolated_pipes"])
    assert facts["pipes_losing_supply"] == len(shown["unsupplied_pipes"])
    pipes = len(shown["isolated_pipes"]) + len(shown["unsupplied_pipes"])
    assert len(book["Pipes"]) - 1 == pipes


@pytest.mark.usefixtures("fixture_isolation")
def test_a_viewer_exports_affected_customers_and_it_is_logged() -> None:
    broken = fixture_id("pipes", "ISO-P-V1-J2")
    body = {"table": "isolation_customers", "pipe_id": broken, "failed_valve_ids": []}
    before = log_count()

    book = sheets(export_table(client_for(Role.VIEWER), body))

    (rows,) = book.values()
    assert rows[0][:2] == ("nomor_sambungan", "name")
    assert {row[0] for row in rows[1:]} == {"ISO-C1", "ISO-C2", "ISO-C4"}
    assert log_count() == before + 1
    log = last_log()
    assert (log["kind"], log["table_name"], log["format"]) == (
        "table",
        "isolation_customers",
        "xlsx",
    )
    assert log["scope"] == {"pipe_id": broken, "failed_valve_ids": []}
    assert log["row_counts"] == {"Affected Customers": 3}


@pytest.mark.usefixtures("fixture_network")
def test_a_report_tab_exports_with_its_total_and_filters_line() -> None:
    filters = {"pipes": {"material": ["PVC"]}}
    body = {"table": "report", "name": "pipe_length", "group_by": ["material"], "filters": filters}

    book = sheets(export_table(client_for(Role.VIEWER), body))

    (rows,) = book.values()
    assert rows[0] == ("material", "length_km")
    assert rows[1][0] == "PVC"
    assert rows[2][0] == "Total"
    assert rows[-1][0] == 'Filters applied: pipes {"material": ["PVC"]}'
    log = last_log()
    assert (log["kind"], log["table_name"]) == ("report", "report:pipe_length")
    assert log["filters"] == filters


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize(
    ("body", "first_column"),
    [
        ({"table": "search", "q": "KRW-01"}, "layer"),
        ({"table": "trace", "feature": {"layer": "nodes", "id": 0}, "direction": "upstream"}, None),
        ({"table": "pipe_customers", "pipe_id": 0}, "nomor_sambungan"),
    ],
)
def test_every_other_dock_table_exports(body: dict[str, Any], first_column: str | None) -> None:
    if body["table"] == "trace":
        body["feature"]["id"] = fixture_id("nodes", "FIX-J5")
    if body["table"] == "pipe_customers":
        body["pipe_id"] = fixture_id("pipes", "FIX-P-J3-J5")

    book = sheets(export_table(client_for(Role.VIEWER), body))

    (rows,) = book.values()
    assert len(rows) > 1
    assert rows[0][0] == (first_column or "asset_code")


@pytest.mark.usefixtures("fixture_network")
def test_moved_customers_export_with_their_from_pipe() -> None:
    customer = fixture_id("customers", "FIX-C1")
    body = {"table": "moved_customers", "from_pipe": "PIP-000099", "customer_ids": [customer]}

    (rows,) = sheets(export_table(client_for(Role.EDITOR), body)).values()

    header = rows[0]
    assert rows[1][header.index("from_pipe")] == "PIP-000099"
    assert rows[1][header.index("distance_m")] >= 0


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", [Role.ADMIN, Role.EDITOR])
def test_editors_and_admins_export_the_validation_tab(role: Role) -> None:
    (rows,) = sheets(export_table(client_for(role), {"table": "validation"})).values()

    assert rows[0] == ("check_code", "severity", "layer", "code", "message")


@pytest.mark.django_db
def test_a_viewer_has_no_validation_to_export() -> None:
    assert export_table(client_for(Role.VIEWER), {"table": "validation"}).status_code == 403


@pytest.mark.django_db
def test_an_unknown_table_is_422_and_nobody_without_a_role_exports() -> None:
    assert export_table(client_for(Role.VIEWER), {"table": "users"}).status_code == 422
    assert export_table(client_for(None), {"table": "validation"}).status_code == 403
    assert export_table(Client(), {"table": "validation"}).status_code == 401


@pytest.mark.django_db
def test_a_report_with_a_group_by_not_in_the_registry_is_422() -> None:
    body = {"table": "report", "name": "pipe_length", "group_by": ["customer_status"]}

    response = export_table(client_for(Role.VIEWER), body)

    assert response.status_code == 422
    assert response.json()["rule"] == "INVALID_GROUP_BY"
