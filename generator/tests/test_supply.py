"""Acceptance: every Zone is reachable from the Source with closed boundary Valves treated as
closed, and each Zone has 1-2 Bulk Meters with its Metered Zone."""

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from tests.gpkg_reader import read_layer
from tests.manifest import manifest
from tests.network_reader import NetworkLayers, read_network


def supplied_pipes(network: NetworkLayers) -> set[str]:
    """Pipes reachable from the Source over In Service Pipes; a Closed Valve passes nothing
    (schema.md § Analysis semantics)."""

    def passes(code: str) -> bool:
        node = network.nodes[code]
        closed = node["node_type"] == "Valve" and node["normal_position"] == "Closed"
        return node["asset_status"] == "In Service" and not closed

    at: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pipe in network.pipes:
        if pipe["asset_status"] == "In Service":
            at[pipe["start_node"]].append(pipe)
            at[pipe["end_node"]].append(pipe)
    source = next(c for c, n in network.nodes.items() if n["node_type"] == "Source")
    reached, frontier = set(), [source]
    while frontier:
        code = frontier.pop()
        for pipe in at[code]:
            if pipe["asset_code"] in reached:
                continue
            reached.add(pipe["asset_code"])
            frontier += [n for n in (pipe["start_node"], pipe["end_node"]) if passes(n)]
    return reached


def pipe_zone(pipe: dict[str, Any], zones: list[dict[str, Any]]) -> str | None:
    """The Zone holding most of the Pipe's length (schema.md § Relationships)."""
    best = max(zones, key=lambda z: pipe["geom"].intersection(z["geom"]).length)
    return str(best["code"]) if pipe["geom"].intersection(best["geom"]).length > 0 else None


def test_every_zone_is_reachable_from_the_source(gpkg: Path) -> None:
    network = read_network(gpkg)
    zones = read_layer(gpkg, "zones")
    supplied = supplied_pipes(network)
    reached = {pipe_zone(p, zones) for p in network.pipes if p["asset_code"] in supplied}
    assert {z["code"] for z in zones} <= reached


def test_every_in_service_pipe_is_supplied(gpkg: Path) -> None:
    """Stronger than the acceptance line: no unintended validation check 5 findings."""
    network = read_network(gpkg)
    supplied = supplied_pipes(network)
    deliberate = manifest(gpkg, "UNSUPPLIED_PIPE")
    unsupplied = [
        p["asset_code"]
        for p in network.pipes
        if p["asset_status"] == "In Service"
        and p["asset_code"] not in supplied
        and ("pipes", p["asset_code"]) not in deliberate
    ]
    assert unsupplied == []


def test_each_zone_has_one_or_two_bulk_meters_metering_it(gpkg: Path) -> None:
    network = read_network(gpkg)
    metering = Counter(
        n["metered_zone"]
        for n in network.nodes.values()
        if n["node_type"] == "Bulk Meter" and n["metered_zone"]
    )
    for zone in read_layer(gpkg, "zones"):
        assert 1 <= metering[zone["code"]] <= 2, zone["code"]


def test_boundary_valves_are_closed_isolating_valves(gpkg: Path) -> None:
    network = read_network(gpkg)
    closed = [n for n in network.nodes.values() if n["normal_position"] == "Closed"]
    assert closed
    assert {n["valve_kind"] for n in closed} <= {"Gate", "Butterfly"}


def test_pipes_change_zone_only_at_a_closed_valve_or_bulk_meter(gpkg: Path) -> None:
    """DMA behaviour: a Pipe runs more than 3 m into one Zone at most, so it never links two
    Zones. The boundary Node sits ~1 m inside one Zone, and a road clipping a boundary corner
    by under 3 m is not a crossing."""
    network = read_network(gpkg)
    zones = read_layer(gpkg, "zones")
    deliberate = manifest(gpkg, "OPEN_ZONE_BOUNDARY")
    zones_at: dict[str, set[str]] = defaultdict(set)
    for pipe in network.pipes:
        if ("pipes", pipe["asset_code"]) in deliberate:
            continue
        inside = set()
        for zone in zones:
            hit = pipe["geom"].intersection(zone["geom"])
            if any(part.length > 3.0 for part in getattr(hit, "geoms", [hit])):
                inside.add(zone["code"])
        assert len(inside) <= 1, pipe["asset_code"]
        for end in (pipe["start_node"], pipe["end_node"]):
            zones_at[end] |= inside
    for code, seen in zones_at.items():
        node = network.nodes[code]
        if len(seen) > 1:
            assert node["node_type"] == "Bulk Meter" or node["normal_position"] == "Closed", code
