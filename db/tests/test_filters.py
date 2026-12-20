"""network.<layer>_filtered(spec): the one place a filter spec becomes SQL (slices.md § S14).

Fields combine with AND, values within a field with OR, and ranges are inclusive
(docs/spec/ui.md § Filters).
"""

from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb

from .network import add_customer, add_node, add_pipe, raises_rule, scalar


def pipes(db: psycopg.Connection, *attrs: dict[str, Any]) -> list[int]:
    """One Pipe per `attrs`, side by side 20 m apart, each between two Junctions."""
    ids = []
    for i, values in enumerate(attrs):
        x = 20.0 * i
        start, end = add_node(db, "Junction", x, 0), add_node(db, "Junction", x, 10)
        ids.append(add_pipe(db, start, end, (x, 0), (x, 10), **values))
    return ids


def filtered(db: psycopg.Connection, layer: str, spec: Any) -> set[int]:
    rows = db.execute(f"SELECT id FROM network.{layer}_filtered(%s)", (Jsonb(spec),)).fetchall()
    return {int(row[0]) for row in rows}


@pytest.fixture
def acp_pipes(db: psycopg.Connection) -> list[int]:
    return pipes(
        db,
        {"material": "ACP", "installation_year": 1980},
        {"material": "ACP", "installation_year": 1995},
        {"material": "ACP", "installation_year": 2005},
        {"material": "PVC", "installation_year": 1980},
        {"material": "DCIP", "installation_year": 1990},
        {"material": "ACP", "installation_year": None},
    )


def test_an_empty_spec_keeps_every_pipe(db: psycopg.Connection, acp_pipes: list[int]) -> None:
    assert filtered(db, "pipes", {}) == set(acp_pipes)


def test_values_within_a_field_combine_with_or(
    db: psycopg.Connection, acp_pipes: list[int]
) -> None:
    _, _, _, pvc80, dcip90, _ = acp_pipes

    assert filtered(db, "pipes", {"material": ["PVC", "DCIP"]}) == {pvc80, dcip90}


def test_fields_combine_with_and_and_ranges_are_inclusive(
    db: psycopg.Connection, acp_pipes: list[int]
) -> None:
    acp80, acp95, _, _, _, _ = acp_pipes

    spec = {"material": ["ACP"], "installation_year": {"max": 1995}}

    assert filtered(db, "pipes", spec) == {acp80, acp95}


@pytest.mark.parametrize(
    "spec",
    [
        {"colour": ["red"]},
        {"material": "ACP"},
        {"installation_year": [1995]},
        {"installation_year": {"max": "1995"}},
        {"installation_year": {"max": 1995, "step": 5}},
        ["material"],
    ],
)
def test_an_unknown_field_or_malformed_spec_is_invalid_filter(
    db: psycopg.Connection, spec: Any
) -> None:
    with raises_rule("INVALID_FILTER"):
        filtered(db, "pipes", spec)


def test_a_field_of_another_layer_is_invalid_filter(db: psycopg.Connection) -> None:
    with raises_rule("INVALID_FILTER"):
        filtered(db, "pipes", {"customer_status": ["Active"]})


@pytest.mark.usefixtures("fixture_network")
def test_zone_matches_the_derived_zone_by_code(db: psycopg.Connection) -> None:
    fixture = filtered(db, "pipes", {})
    # ORIGIN of tests/network.py lies outside both fixture Zones.
    (outside,) = pipes(db, {})

    assert filtered(db, "pipes", {"zone": ["ZN-01"]}) == fixture
    assert filtered(db, "pipes", {"zone": ["ZN-02"]}) == set()
    assert outside not in filtered(db, "pipes", {"zone": ["ZN-01", "ZN-02"]})


NODE_LAYERS = {
    "valves": "Valve",
    "junctions": "Junction",
    "hydrants": "Hydrant",
    "bulk_meters": "Bulk Meter",
    "pumps": "Pump",
    "reservoirs": "Reservoir",
    "sources": "Source",
}


@pytest.mark.parametrize(("layer", "node_type"), NODE_LAYERS.items())
def test_each_node_layer_holds_only_its_node_type(
    db: psycopg.Connection, layer: str, node_type: str
) -> None:
    ids = {t: add_node(db, t, 10.0 * i, 0) for i, t in enumerate(NODE_LAYERS.values())}
    planned = add_node(db, node_type, 0, 50, asset_status="Planned")

    assert filtered(db, layer, {}) == {ids[node_type], planned}
    assert filtered(db, layer, {"asset_status": ["Planned"]}) == {planned}


def test_valves_filter_on_kind_position_and_operable(db: psycopg.Connection) -> None:
    gate = add_node(db, "Valve", 0, 0)
    stuck = add_node(db, "Valve", 10, 0, operable=False)
    closed = add_node(db, "Valve", 20, 0, normal_position="Closed")
    washout = add_node(db, "Valve", 30, 0, valve_kind="Washout")

    assert filtered(db, "valves", {"operable": [False]}) == {stuck}
    assert filtered(db, "valves", {"normal_position": ["Closed"]}) == {closed}
    assert filtered(db, "valves", {"valve_kind": ["Gate", "Washout"], "operable": [True]}) == {
        gate,
        closed,
        washout,
    }


def test_a_valve_field_on_another_node_layer_is_invalid_filter(db: psycopg.Connection) -> None:
    with raises_rule("INVALID_FILTER"):
        filtered(db, "junctions", {"operable": [True]})


def test_customers_filter_on_status_golongan_tarif_kelompok_and_meter_size(
    db: psycopg.Connection,
) -> None:
    (pipe,) = pipes(db, {})

    def customer(nomor: str, status: str, golongan: str | None, meter: str | None) -> int:
        gt = scalar(db, "SELECT id FROM network.golongan_tarif WHERE code = %s", (golongan,))
        return add_customer(
            db, pipe, nomor, customer_status=status, golongan_tarif_id=gt, meter_size=meter
        )

    closed_r2 = customer("C-1", "Temporarily Closed", "R2", '½"')
    active_r2 = customer("C-2", "Active", "R2", '¾"')
    closed_r1 = customer("C-3", "Temporarily Closed", "R1", None)
    closed_n1 = customer("C-4", "Temporarily Closed", "N1", '½"')

    spec = {"customer_status": ["Temporarily Closed"], "golongan_tarif": ["R2"]}
    assert filtered(db, "customers", spec) == {closed_r2}
    # R1 is Kelompok I, R2 Kelompok II and N1 Kelompok III.
    assert filtered(db, "customers", {"kelompok": ["I", "III"]}) == {closed_r1, closed_n1}
    assert filtered(db, "customers", {"meter_size": ['¾"', '½"']}) == {
        closed_r2,
        active_r2,
        closed_n1,
    }


@pytest.mark.usefixtures("fixture_network")
def test_customers_filter_on_the_derived_zone(db: psycopg.Connection) -> None:
    (c1,) = filtered(db, "customers", {})

    assert filtered(db, "customers", {"zone": ["ZN-01"]}) == {c1}
    assert filtered(db, "customers", {"zone": ["ZN-02"]}) == set()
