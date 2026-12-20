"""POST /api/analysis/isolation: Valve Isolation for every role (S10, US-19/20)."""

from typing import Any

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for


def fixture_id(table: str, legacy_code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id FROM network.{table} WHERE legacy_code = %s", [legacy_code])
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


def isolate(client: Client, body: object) -> tuple[int, Any]:
    response = client.post("/api/analysis/isolation", body, content_type="application/json")
    return response.status_code, response.json()


@pytest.mark.usefixtures("fixture_isolation")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_isolates_a_break(role: Role) -> None:
    broken = fixture_id("pipes", "ISO-P-V1-J2")

    status, body = isolate(client_for(role), {"pipe_id": broken, "failed_valve_ids": []})

    assert status == 200
    assert {v["id"] for v in body["valves"]} == {
        fixture_id("nodes", code) for code in ["ISO-V1", "ISO-V2", "ISO-V6"]
    }
    assert {c["nomor_sambungan"] for c in body["customers"]} == {"ISO-C1", "ISO-C2", "ISO-C4"}
    assert len(body["isolated_pipes"]) == 4
    assert len(body["unsupplied_pipes"]) == 3


@pytest.mark.usefixtures("fixture_isolation")
def test_a_failed_valve_is_passed_over() -> None:
    broken = fixture_id("pipes", "ISO-P-V1-J2")
    v6 = fixture_id("nodes", "ISO-V6")

    _, body = isolate(client_for(Role.VIEWER), {"pipe_id": broken, "failed_valve_ids": [v6]})

    assert [v["id"] for v in body["failed_valves"]] == [v6]
    assert v6 not in {v["id"] for v in body["valves"]}


@pytest.mark.django_db
def test_an_unknown_pipe_is_rejected_with_its_rule_code() -> None:
    status, body = isolate(client_for(Role.VIEWER), {"pipe_id": 999999999, "failed_valve_ids": []})

    assert status == 422
    assert body["rule"] == "FEATURE_NOT_FOUND"


@pytest.mark.django_db
def test_isolation_needs_a_session_and_a_role() -> None:
    body = {"pipe_id": 1, "failed_valve_ids": []}
    assert isolate(Client(), body)[0] == 401
    assert isolate(client_for(None), body)[0] == 403
