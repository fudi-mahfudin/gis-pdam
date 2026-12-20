"""Coded values, Asset Codes and the attribute rules of dummy-data.md, as S2 stores them."""

import re
from collections import Counter
from pathlib import Path

from tests.gpkg_reader import read_layer
from tests.network_reader import read_network

# network.coded_values (db/migrations/20261220000200_network_domains.sql).
DOMAINS: dict[str, set[object]] = {
    "asset_status": {"Planned", "In Service", "Abandoned"},
    "node_type": {"Junction", "Valve", "Hydrant", "Bulk Meter", "Pump", "Reservoir", "Source"},
    "valve_kind": {"Gate", "Butterfly", "PRV", "Check", "Air Release", "Washout", None},
    "normal_position": {"Open", "Closed", None},
    "reservoir_type": {"Ground", "Elevated", None},
    "pipe_class": {"Transmission", "Distribution", "Service"},
    "distribution_order": {"Primary", "Secondary", "Tertiary", "Pelayanan", None},
    "material": {"PVC", "HDPE", "DCIP", "Steel", "GIP", "ACP", "Unknown"},
    "nominal_diameter_mm": {
        15,
        20,
        25,
        32,
        40,
        50,
        63,
        75,
        90,
        100,
        110,
        150,
        160,
        200,
        225,
        250,
        300,
        315,
        350,
        400,
        450,
        500,
        600,
        700,
        800,
    },
}
PREFIX = {
    "Junction": "JCT",
    "Valve": "VLV",
    "Hydrant": "HYD",
    "Bulk Meter": "BMT",
    "Pump": "PMP",
    "Reservoir": "RSV",
    "Source": "SRC",
}
VALVE_ONLY = ("valve_kind", "normal_position", "operable")


def test_every_coded_value_is_in_its_domain(gpkg: Path) -> None:
    network = read_network(gpkg)
    for row in [*network.nodes.values(), *network.pipes]:
        for column, allowed in DOMAINS.items():
            if column in row:
                assert row[column] in allowed, (row["asset_code"], column, row[column])


def test_distribution_order_is_set_for_exactly_the_distribution_pipes(gpkg: Path) -> None:
    for pipe in read_network(gpkg).pipes:
        assert (pipe["distribution_order"] is not None) == (pipe["pipe_class"] == "Distribution")


def test_valve_attributes_are_on_valves_only_and_required_there(gpkg: Path) -> None:
    for node in read_network(gpkg).nodes.values():
        is_valve = node["node_type"] == "Valve"
        assert all((node[c] is not None) == is_valve for c in VALVE_ONLY), node["asset_code"]


def test_asset_codes_are_sequential_per_type(gpkg: Path) -> None:
    network = read_network(gpkg)
    by_type: dict[str, list[str]] = {}
    for code, node in network.nodes.items():
        by_type.setdefault(node["node_type"], []).append(code)
    for node_type, codes in by_type.items():
        expected = [f"{PREFIX[node_type]}-{i:06d}" for i in range(1, len(codes) + 1)]
        assert sorted(codes) == expected
    pipe_codes = [p["asset_code"] for p in network.pipes]
    assert pipe_codes == [f"PIP-{i:06d}" for i in range(1, len(pipe_codes) + 1)]
    assert all(re.fullmatch(r"[A-Z]{3}-\d{6}", c) for c in [*network.nodes, *pipe_codes])


def test_metered_zones_name_real_zones(gpkg: Path) -> None:
    codes = {z["code"] for z in read_layer(gpkg, "zones")}
    for node in read_network(gpkg).nodes.values():
        assert node["metered_zone"] is None or node["metered_zone"] in codes


def test_the_supply_chain_is_one_source_one_reservoir_two_pumps(gpkg: Path) -> None:
    network = read_network(gpkg)
    types = Counter(n["node_type"] for n in network.nodes.values())
    kinds = Counter(n["valve_kind"] for n in network.nodes.values())
    assert (types["Source"], types["Reservoir"], types["Pump"]) == (1, 1, 2)
    assert kinds["Check"] == 2
    assert kinds["PRV"] == 1
    assert kinds["Air Release"] >= 1
    assert types["Hydrant"] >= 1
    transmission = [p for p in network.pipes if p["pipe_class"] == "Transmission"]
    assert {p["material"] for p in transmission} == {"DCIP"}
    assert {p["nominal_diameter_mm"] for p in transmission} <= {600, 700}


def test_hydrants_sit_on_their_own_short_pelayanan_stub(gpkg: Path) -> None:
    network = read_network(gpkg)
    for pipe in network.pipes:
        ends = [network.nodes[pipe[k]]["node_type"] for k in ("start_node", "end_node")]
        if "Hydrant" in ends:
            assert pipe["distribution_order"] == "Pelayanan"
            assert pipe["nominal_diameter_mm"] == 75
            assert 2.0 <= pipe["geom"].length <= 3.0


def test_karawaci_valve_and_material_mix(karawaci_gpkg: Path) -> None:
    network = read_network(karawaci_gpkg)
    kinds = Counter(n["valve_kind"] for n in network.nodes.values())
    assert kinds["Washout"] >= 50
    assert kinds["Air Release"] >= 15
    isolating = [n for n in network.nodes.values() if n["valve_kind"] in ("Gate", "Butterfly")]
    inoperable = sum(not n["operable"] for n in isolating) / len(isolating)
    assert 0.03 <= inoperable <= 0.07
    unknown = sum(p["material"] == "Unknown" for p in network.pipes) / len(network.pipes)
    assert 0.01 <= unknown <= 0.05
    years = [p["installation_year"] for p in network.pipes if p["installation_year"]]
    assert min(years) >= 1985
    assert max(years) <= 2024
    for pipe in network.pipes:
        if pipe["material"] in ("ACP", "GIP"):
            assert pipe["installation_year"] is None or pipe["installation_year"] <= 2000
