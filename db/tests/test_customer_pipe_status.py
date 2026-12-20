"""Rule 7 (S9): Active and Temporarily Closed Customers are on an In Service Pipe, both ways."""

import psycopg
import pytest

from .edits import update_pipe
from .network import add_customer, add_node, add_pipe, raises_rule


def a_pipe(db: psycopg.Connection, asset_status: str = "In Service", y: float = 0) -> int:
    a, b = add_node(db, "Junction", 0, y), add_node(db, "Junction", 100, y)
    return add_pipe(db, a, b, (0, y), (100, y), asset_status=asset_status)


@pytest.mark.parametrize("status", ["Active", "Temporarily Closed"])
def test_an_active_customer_cannot_be_attached_to_a_planned_pipe(
    db: psycopg.Connection, status: str
) -> None:
    pipe = a_pipe(db, "Planned")

    with raises_rule("CUSTOMER_PIPE_STATUS"):
        add_customer(db, pipe, "KRW-01-000001", customer_status=status)


@pytest.mark.parametrize("pipe_status", ["Planned", "Abandoned"])
def test_a_disconnected_customer_can_be_on_any_pipe(
    db: psycopg.Connection, pipe_status: str
) -> None:
    add_customer(db, a_pipe(db, pipe_status), "KRW-01-000001", customer_status="Disconnected")


def test_reconnecting_a_customer_on_an_abandoned_pipe_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db, "Abandoned")
    customer = add_customer(db, pipe, "KRW-01-000001", customer_status="Disconnected")

    with raises_rule("CUSTOMER_PIPE_STATUS"):
        db.execute(
            "UPDATE network.customers SET customer_status = 'Active' WHERE id = %s", (customer,)
        )


def test_moving_an_active_customer_to_a_planned_pipe_is_rejected(db: psycopg.Connection) -> None:
    customer = add_customer(db, a_pipe(db), "KRW-01-000001")
    planned = a_pipe(db, "Planned", y=20)

    with raises_rule("CUSTOMER_PIPE_STATUS"):
        db.execute("UPDATE network.customers SET pipe_id = %s WHERE id = %s", (planned, customer))


@pytest.mark.parametrize("pipe_status", ["Abandoned", "Planned"])
def test_a_pipe_with_active_customers_cannot_leave_service(
    db: psycopg.Connection, pipe_status: str
) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001", customer_status="Temporarily Closed")

    with raises_rule("PIPE_HAS_ACTIVE_CUSTOMERS"):
        update_pipe(db, pipe, 1, {"asset_status": pipe_status})


def test_a_pipe_with_active_customers_cannot_be_abandoned_directly(
    db: psycopg.Connection,
) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("PIPE_HAS_ACTIVE_CUSTOMERS"):
        db.execute("UPDATE network.pipes SET asset_status = 'Abandoned' WHERE id = %s", (pipe,))


def test_a_pipe_with_only_disconnected_customers_can_be_abandoned(
    db: psycopg.Connection,
) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001", customer_status="Disconnected")

    change_set = update_pipe(db, pipe, 1, {"asset_status": "Abandoned"})

    assert change_set["feature"] == {"layer": "pipes", "id": pipe}
