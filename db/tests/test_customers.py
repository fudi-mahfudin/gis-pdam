"""Customers: on a Distribution or Service Pipe, with a unique Nomor Sambungan."""

from typing import Any

import psycopg
import pytest

from .network import add_customer, add_node, add_pipe, raises_rule, scalar


def a_pipe(db: psycopg.Connection, **attrs: Any) -> int:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    return add_pipe(db, a, b, (0, 0), (100, 0), **attrs)


TRANSMISSION = {"pipe_class": "Transmission", "distribution_order": None}


@pytest.mark.parametrize("attrs", [{}, {"pipe_class": "Service", "distribution_order": None}])
def test_customer_on_a_distribution_or_service_pipe_is_accepted(
    db: psycopg.Connection, attrs: dict[str, Any]
) -> None:
    add_customer(db, a_pipe(db, **attrs), "KRW-01-000001")


def test_customer_on_a_transmission_pipe_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db, **TRANSMISSION)

    with raises_rule("CUSTOMER_PIPE_CLASS"):
        add_customer(db, pipe, "KRW-01-000001")


def test_moving_a_customer_to_a_transmission_pipe_is_rejected(db: psycopg.Connection) -> None:
    customer = add_customer(db, a_pipe(db), "KRW-01-000001")
    transmission = a_pipe(db, **TRANSMISSION)

    with raises_rule("CUSTOMER_PIPE_CLASS"):
        db.execute(
            "UPDATE network.customers SET pipe_id = %s WHERE id = %s", (transmission, customer)
        )


def test_making_a_pipe_with_customers_transmission_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("CUSTOMER_PIPE_CLASS"):
        db.execute(
            "UPDATE network.pipes SET pipe_class = 'Transmission', distribution_order = NULL"
            " WHERE id = %s",
            (pipe,),
        )


def test_duplicate_nomor_sambungan_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001")

    with raises_rule("NOMOR_SAMBUNGAN_TAKEN"):
        add_customer(db, pipe, "KRW-01-000001")


def test_renaming_to_a_taken_nomor_sambungan_is_rejected(db: psycopg.Connection) -> None:
    pipe = a_pipe(db)
    add_customer(db, pipe, "KRW-01-000001")
    other = add_customer(db, pipe, "KRW-01-000002")

    with raises_rule("NOMOR_SAMBUNGAN_TAKEN"):
        db.execute(
            "UPDATE network.customers SET nomor_sambungan = 'KRW-01-000001' WHERE id = %s",
            (other,),
        )


@pytest.mark.parametrize(
    "attrs", [{"customer_status": "Closed"}, {"customer_status": None}, {"meter_size": '3"'}]
)
def test_customer_value_outside_its_domain_is_rejected(
    db: psycopg.Connection, attrs: dict[str, Any]
) -> None:
    pipe = a_pipe(db)

    with raises_rule("INVALID_VALUE"):
        add_customer(db, pipe, "KRW-01-000001", **attrs)


def test_customer_takes_its_meter_and_golongan_tarif(db: psycopg.Connection) -> None:
    tarif = scalar(db, "SELECT id FROM network.golongan_tarif WHERE code = 'R2'")
    add_customer(
        db,
        a_pipe(db),
        "KRW-01-000001",
        name="Budi",
        address="Jl. Imam Bonjol 1",
        golongan_tarif_id=tarif,
        customer_status="Temporarily Closed",
        connection_date="2019-03-01",
        meter_serial="M-1",
        meter_size='½"',
        meter_brand="Linflow",
        meter_installation_year=2019,
    )


def test_golongan_tarif_is_seeded_with_the_tirta_benteng_codes(db: psycopg.Connection) -> None:
    rows = db.execute(
        "SELECT kelompok, string_agg(code, ' ' ORDER BY id) FROM network.golongan_tarif"
        " GROUP BY kelompok ORDER BY kelompok"
    ).fetchall()
    assert rows == [
        ("I", "S1 S2 R1"),
        ("II", "R2 R3 R4 R5"),
        ("III", "IP N1 N2 N3 N4 IND BSH"),
        ("Khusus", "K"),
    ]
