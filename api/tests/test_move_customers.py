"""S9: "Move n Customers to nearest Pipe and retry", the fix for PIPE_HAS_CUSTOMERS and
PIPE_HAS_ACTIVE_CUSTOMERS (ui.md § Rejection banner)."""

from typing import Any

import pytest
from django.db import connection
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_editing import post
from tests.test_features import feature_id
from tests.test_saving import patch

ABANDON = {"asset_status": "Abandoned"}


def add_customers(pipe: int, *xy: tuple[float, float]) -> None:
    """Active Customers on `pipe` at x, y m from the fixture origin (db/fixtures/network.sql)."""
    with connection.cursor() as cursor:
        for i, (x, y) in enumerate(xy, start=11):
            cursor.execute(
                "INSERT INTO network.customers (nomor_sambungan, geom, customer_status, pipe_id)"
                " SELECT %s, ST_Translate(ST_Transform(ST_SetSRID("
                "ST_MakePoint(106.603, -6.188), 4326), 32748), %s, %s), 'Active', %s",
                [f"KRW-01-{i:06d}", x, y, pipe],
            )


def customers_on(pipe: int) -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT nomor_sambungan FROM network.customers WHERE pipe_id = %s ORDER BY 1", [pipe]
        )
        return [row[0] for row in cursor.fetchall()]


def move(pipe: int, retry: dict[str, Any], editor: Client | None = None) -> Any:
    return post(
        editor or client_for(Role.EDITOR),
        "/api/customers/move-to-nearest",
        {"pipe_id": pipe, "retry": retry},
    )


@pytest.mark.usefixtures("fixture_network")
def test_abandoning_a_pipe_with_customers_is_rejected_then_fixed_by_the_move() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J4")
    add_customers(pipe, (20, 290), (30, 280), (80, 290))
    editor = client_for(Role.EDITOR)
    rejected = patch(editor, f"/api/pipes/{pipe}", {"version": 1, "attributes": ABANDON})
    assert rejected.status_code == 422
    assert rejected.json()["rule"] == "PIPE_HAS_ACTIVE_CUSTOMERS"

    response = move(pipe, {"operation": "updatePipe", "version": 1, "attributes": ABANDON}, editor)

    assert response.status_code == 200, response.content
    body = response.json()
    assert [m["nomor_sambungan"] for m in body["moved"]] == [
        "KRW-01-000011",
        "KRW-01-000012",
        "KRW-01-000013",
    ]
    assert [m["pipe"]["id"] for m in body["moved"]] == [
        feature_id("pipes", "FIX-P-J4-J1"),
        feature_id("pipes", "FIX-P-J4-J1"),
        feature_id("pipes", "FIX-P-J2-J3"),
    ]
    assert len(body["move"]["updated"]["customers"]) == 3
    assert body["retry"]["updated"]["pipes"][0]["properties"]["version"] == 2
    assert customers_on(pipe) == []


@pytest.mark.usefixtures("fixture_network")
def test_deleting_a_pipe_with_customers_after_the_move() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J4")
    add_customers(pipe, (20, 290))

    response = move(pipe, {"operation": "deletePipe", "version": 1})

    assert response.status_code == 200, response.content
    assert response.json()["retry"]["deleted"]["pipes"] == [pipe]
    assert response.json()["moved"][0]["pipe"]["id"] == feature_id("pipes", "FIX-P-J4-J1")


@pytest.mark.usefixtures("fixture_network")
def test_a_customer_with_no_pipe_within_50_m_rejects_the_whole_operation() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")  # its Customer is 50.2 m from any other Pipe

    response = move(pipe, {"operation": "deletePipe", "version": 1})

    assert response.status_code == 422
    assert response.json()["rule"] == "NO_PIPE_NEARBY"
    assert response.json()["feature_ids"] == [feature_id("customers", "FIX-C1")]
    assert customers_on(pipe) == ["KRW-01-000001"]


@pytest.mark.usefixtures("fixture_network")
def test_a_stale_retry_moves_no_customer() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J4")
    add_customers(pipe, (20, 290))

    response = move(pipe, {"operation": "updatePipe", "version": 7, "attributes": ABANDON})

    assert response.status_code == 409
    assert customers_on(pipe) == ["KRW-01-000011"]
