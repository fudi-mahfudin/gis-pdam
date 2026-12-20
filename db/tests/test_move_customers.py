"""Move Customers to the nearest Pipe (S9): the fix for PIPE_HAS_CUSTOMERS and
PIPE_HAS_ACTIVE_CUSTOMERS (ui.md § Rejection banner)."""

from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .edits import end_load, ids, loaded, move_customers_to_nearest, this_operation, update_pipe
from .network import add_customer, add_node, add_pipe, point, raises_rule, scalar

TRANSMISSION = {"pipe_class": "Transmission", "distribution_order": None}


def pipe_at(db: psycopg.Connection, y: float, **attrs: object) -> int:
    """A 100 m Pipe along y, from x = 0 to 100."""
    a, b = add_node(db, "Junction", 0, y), add_node(db, "Junction", 100, y)
    return add_pipe(db, a, b, (0, y), (100, y), **attrs)


def customers_on(db: psycopg.Connection, pipe: int, *xy: tuple[float, float]) -> list[int]:
    return [
        add_customer(db, pipe, f"KRW-01-{i:06d}", geom=point(x, y))
        for i, (x, y) in enumerate(xy, start=1)
    ]


def pipe_of(db: psycopg.Connection, customer: int) -> int:
    return int(scalar(db, "SELECT pipe_id FROM network.customers WHERE id = %s", (customer,)))


def test_customers_move_to_the_nearest_eligible_pipe(db: psycopg.Connection) -> None:
    loaded(db)
    old, south, north = pipe_at(db, 0), pipe_at(db, -30), pipe_at(db, 30)
    a, b, c = customers_on(db, old, (10, -5), (50, 8), (90, -2))
    end_load(db)

    result = move_customers_to_nearest(db, old)

    assert [pipe_of(db, x) for x in (a, b, c)] == [south, north, south]
    moved = {m["id"]: m for m in result["moved"]}
    assert sorted(moved) == [a, b, c]
    assert moved[b]["from_pipe"]["id"] == old
    assert moved[b]["pipe"]["id"] == north
    assert round(moved[b]["distance_m"]) == 22
    assert ids(result["change_set"], "updated", "customers") == [a, b, c]
    assert this_operation(db) == [("move-customers",)]


def test_only_in_service_distribution_or_service_pipes_take_them(db: psycopg.Connection) -> None:
    old = pipe_at(db, 0)
    pipe_at(db, 5, **TRANSMISSION)
    pipe_at(db, -5, asset_status="Planned")
    service = pipe_at(db, 40, pipe_class="Service", distribution_order=None)
    (customer,) = customers_on(db, old, (50, 1))

    move_customers_to_nearest(db, old)

    assert pipe_of(db, customer) == service


def test_a_customer_too_far_from_any_other_pipe_rejects_the_whole_move(
    db: psycopg.Connection,
) -> None:
    old = pipe_at(db, 0)
    pipe_at(db, -30)
    near, far = customers_on(db, old, (50, -5), (50, 30))  # far: 60 m from the south Pipe
    db.execute("SAVEPOINT before")

    with raises_rule("NO_PIPE_NEARBY") as rejection:
        move_customers_to_nearest(db, old)

    assert rejection.feature_ids == [far]
    db.execute("ROLLBACK TO SAVEPOINT before")
    assert (pipe_of(db, near), pipe_of(db, far)) == (old, old)


def test_moving_from_an_unknown_pipe_is_feature_not_found(db: psycopg.Connection) -> None:
    with raises_rule("FEATURE_NOT_FOUND"):
        move_customers_to_nearest(db, 999_999)


def test_after_the_move_the_pipe_can_be_abandoned(db: psycopg.Connection) -> None:
    old = pipe_at(db, 0)
    pipe_at(db, -30)
    customers_on(db, old, (10, -5), (50, 8), (90, -2))
    db.execute("SAVEPOINT before")
    with raises_rule("PIPE_HAS_ACTIVE_CUSTOMERS"):
        update_pipe(db, old, 1, {"asset_status": "Abandoned"})
    db.execute("ROLLBACK TO SAVEPOINT before")

    move_customers_to_nearest(db, old)
    change_set = update_pipe(db, old, 1, {"asset_status": "Abandoned"})

    assert ids(change_set, "updated", "pipes") == [old]


def move_and_retry(db: psycopg.Connection, pipe: int, retry: dict[str, object]) -> Any:
    """`network.move_customers_and_retry`: the banner's "Move n Customers … and retry"."""
    return scalar(db, "SELECT network.move_customers_and_retry(%s, %s)", (pipe, Jsonb(retry)))


def test_move_and_retry_deletes_the_emptied_pipe(db: psycopg.Connection) -> None:
    old = pipe_at(db, 0)
    new = pipe_at(db, -30)
    customers = customers_on(db, old, (10, -5), (90, -2))

    result = move_and_retry(db, old, {"operation": "deletePipe", "version": 1})

    assert sorted(c["id"] for c in result["moved"]) == sorted(customers)
    assert ids(result["move"], "updated", "customers") == sorted(customers)
    assert ids(result["retry"], "deleted", "pipes") == [old]
    assert [pipe_of(db, c) for c in customers] == [new, new]


def test_move_and_retry_saves_the_pipe_with_the_rejected_attributes(db: psycopg.Connection) -> None:
    old = pipe_at(db, 0)
    pipe_at(db, -30)
    customers_on(db, old, (50, -5))
    retry = {"operation": "updatePipe", "version": 1, "attributes": {"asset_status": "Abandoned"}}

    result = move_and_retry(db, old, retry)

    assert ids(result["retry"], "updated", "pipes") == [old]
    status = "SELECT asset_status FROM network.pipes WHERE id = %s"
    assert scalar(db, status, (old,)) == "Abandoned"


def test_a_rejected_retry_rejects_the_whole_fix(db: psycopg.Connection) -> None:
    old = pipe_at(db, 0)
    pipe_at(db, -30)
    customers_on(db, old, (50, -5))

    with raises_rule("STALE_VERSION"):
        move_and_retry(db, old, {"operation": "deletePipe", "version": 7})
