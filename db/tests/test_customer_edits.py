"""Editing Customers (S9): add, save, move (keeping the Pipe), Reassign and delete."""

import psycopg
import pytest

from .edits import (
    create_customer,
    delete_customer,
    end_load,
    ids,
    loaded,
    this_operation,
    update_customer,
)
from .network import add_customer, add_node, add_pipe, point, raises_rule, scalar


def pipe_at(db: psycopg.Connection, y: float) -> int:
    a, b = add_node(db, "Junction", 0, y), add_node(db, "Junction", 100, y)
    return add_pipe(db, a, b, (0, y), (100, y))


def nearest_pipe(db: psycopg.Connection, x: float, y: float) -> int | None:
    row = db.execute(
        "SELECT pipe_id FROM network.nearest_pipe(%s::geometry, NULL)", (point(x, y),)
    ).fetchone()
    return None if row is None else int(row[0])


def test_adding_a_customer_returns_it_as_created(db: psycopg.Connection) -> None:
    loaded(db)
    pipe = pipe_at(db, 0)
    end_load(db)

    change_set = create_customer(
        db,
        {
            "nomor_sambungan": "KRW-01-000001",
            "customer_status": "Active",
            "pipe_id": pipe,
            "golongan_tarif": "R2",
            "name": "Ibu Sari",
        },
        40,
        6,
    )

    [created] = change_set["created"]["customers"]
    assert change_set["feature"] == {"layer": "customers", "id": created["id"]}
    assert created["properties"]["pipe_id"] == pipe
    code = scalar(
        db,
        "SELECT g.code FROM network.customers AS c"
        " JOIN network.golongan_tarif AS g ON g.id = c.golongan_tarif_id WHERE c.id = %s",
        (created["id"],),
    )
    assert code == "R2"
    assert this_operation(db) == [("create-customer",)]


@pytest.mark.parametrize("nomor", ["", "  ", None])
def test_a_customer_needs_a_nomor_sambungan(db: psycopg.Connection, nomor: str | None) -> None:
    pipe = pipe_at(db, 0)

    with raises_rule("NOMOR_SAMBUNGAN_MISSING"):
        create_customer(
            db, {"nomor_sambungan": nomor, "customer_status": "Active", "pipe_id": pipe}, 40, 6
        )


def test_adding_a_taken_nomor_sambungan_is_rejected(db: psycopg.Connection) -> None:
    pipe = pipe_at(db, 0)
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("NOMOR_SAMBUNGAN_TAKEN"):
        create_customer(
            db,
            {"nomor_sambungan": "KRW-01-000001", "customer_status": "Active", "pipe_id": pipe},
            40,
            6,
        )


def test_an_unknown_golongan_tarif_is_an_invalid_value(db: psycopg.Connection) -> None:
    pipe = pipe_at(db, 0)
    customer = add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("INVALID_VALUE"):
        update_customer(db, customer, 1, {"golongan_tarif": "XX"})


def test_a_read_only_customer_field_is_an_invalid_value(db: psycopg.Connection) -> None:
    customer = add_customer(db, pipe_at(db, 0), "KRW-01-000001")

    with raises_rule("INVALID_VALUE"):
        update_customer(db, customer, 1, {"version": 7})


def test_a_moved_customer_keeps_its_pipe(db: psycopg.Connection) -> None:
    loaded(db)
    old, other = pipe_at(db, 0), pipe_at(db, 30)
    customer = add_customer(db, old, "KRW-01-000001", geom=point(50, 5))
    end_load(db)

    change_set = update_customer(db, customer, 1, {}, point(50, 26))

    [updated] = change_set["updated"]["customers"]
    assert updated["properties"]["pipe_id"] == old
    assert updated["properties"]["version"] == 2
    assert nearest_pipe(db, 50, 26) == other
    assert this_operation(db) == [("move-customer",)]


def test_reassigning_a_customer_to_another_pipe(db: psycopg.Connection) -> None:
    old, other = pipe_at(db, 0), pipe_at(db, 30)
    customer = add_customer(db, old, "KRW-01-000001", geom=point(50, 26))

    change_set = update_customer(db, customer, 1, {"pipe_id": other})

    [updated] = change_set["updated"]["customers"]
    assert updated["properties"]["pipe_id"] == other


def test_saving_a_customer_with_an_old_version_is_stale(db: psycopg.Connection) -> None:
    customer = add_customer(db, pipe_at(db, 0), "KRW-01-000001")
    db.execute("UPDATE network.customers SET notes = 'x' WHERE id = %s", (customer,))

    with raises_rule("STALE_VERSION"):
        update_customer(db, customer, 1, {"name": "Pak Budi"})


def test_deleting_a_customer(db: psycopg.Connection) -> None:
    loaded(db)
    customer = add_customer(db, pipe_at(db, 0), "KRW-01-000001")
    end_load(db)

    change_set = delete_customer(db, customer, 1)

    assert ids(change_set, "deleted", "customers") == [customer]
    assert this_operation(db) == [("delete-customer",)]
