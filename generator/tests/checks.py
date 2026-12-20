"""The eight Validation Report checks (schema.md § Validation Report checks), computed in
Python on the GeoPackage, so the manifest can be compared with what the data really holds.
Each returns the (layer, feature) it would report."""

from collections import defaultdict
from pathlib import Path
from typing import Any

from shapely import STRtree

from tests.gpkg_reader import read_layer
from tests.network_reader import NetworkLayers, read_network

Found = set[tuple[str, str]]


def _at(network: NetworkLayers) -> dict[str, list[dict[str, Any]]]:
    at: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pipe in network.pipes:
        at[pipe["start_node"]].append(pipe)
        at[pipe["end_node"]].append(pipe)
    return at


def pipe_class_adjacency(path: Path) -> Found:
    """Check 1: a Service or Distribution Pipe joined straight to a Transmission Pipe, other
    than through the Reservoir or a Bulk Meter."""
    network = read_network(path)
    found = set()
    for code, pipes in _at(network).items():
        if network.nodes[code]["node_type"] in ("Reservoir", "Bulk Meter"):
            continue
        if any(p["pipe_class"] == "Transmission" for p in pipes):
            found |= {
                ("pipes", p["asset_code"]) for p in pipes if p["pipe_class"] != "Transmission"
            }
    return found


def no_zone(path: Path) -> Found:
    """Check 2: Nodes and Customers in no Zone, Pipes with none of their length in one."""
    zones = [z["geom"] for z in read_layer(path, "zones")]
    network = read_network(path)
    found = {
        ("nodes", c)
        for c, n in network.nodes.items()
        if not any(z.intersects(n["geom"]) for z in zones)
    }
    found |= {
        ("pipes", p["asset_code"])
        for p in network.pipes
        if not any(z.intersection(p["geom"]).length > 0 for z in zones)
    }
    found |= {
        ("customers", c["nomor_sambungan"])
        for c in read_layer(path, "customers")
        if not any(z.intersects(c["geom"]) for z in zones)
    }
    return found


def crossing_pipes(path: Path) -> Found:
    """Check 3: both Pipes of every pair that crosses with no Node."""
    pipes = read_network(path).pipes
    tree = STRtree([p["geom"] for p in pipes])
    found = set()
    for i, pipe in enumerate(pipes):
        for j in tree.query(pipe["geom"], predicate="crosses"):
            found |= {("pipes", pipe["asset_code"]), ("pipes", pipes[int(j)]["asset_code"])}
    return found


def far_customers(path: Path) -> Found:
    """Check 4: Customers more than 50 m from their Pipe."""
    pipes = {p["asset_code"]: p["geom"] for p in read_layer(path, "pipes")}
    return {
        ("customers", c["nomor_sambungan"])
        for c in read_layer(path, "customers")
        if pipes[c["pipe"]].distance(c["geom"]) > 50.0
    }


def unsupplied_pipes(path: Path) -> Found:
    """Check 5: In Service Pipes not reachable from the Source."""
    from tests.test_supply import supplied_pipes  # noqa: PLC0415 - the one supply trace

    network = read_network(path)
    supplied = supplied_pipes(network)
    return {
        ("pipes", p["asset_code"])
        for p in network.pipes
        if p["asset_status"] == "In Service" and p["asset_code"] not in supplied
    }


def zones_entered(pipe: dict[str, Any], zones: list[dict[str, Any]]) -> set[str]:
    """Zones the Pipe runs more than 3 m into (a boundary Node sits ~1 m inside a Zone)."""
    inside = set()
    for zone in zones:
        hit = pipe["geom"].intersection(zone["geom"])
        if any(part.length > 3.0 for part in getattr(hit, "geoms", [hit])):
            inside.add(zone["code"])
    return inside


def open_zone_boundaries(path: Path) -> Found:
    """Check 6: Pipes that cross a Zone boundary with no Node there at all."""
    zones = read_layer(path, "zones")
    return {
        ("pipes", p["asset_code"])
        for p in read_network(path).pipes
        if len(zones_entered(p, zones)) > 1
    }


def nodes_without_pipes(path: Path) -> Found:
    """Check 7."""
    network = read_network(path)
    degree = network.degree()
    return {("nodes", code) for code in network.nodes if degree[code] == 0}


MERGE_KEYS = ("pipe_class", "distribution_order", "material", "nominal_diameter_mm", "asset_status")


def mergeable_junctions(path: Path) -> Found:
    """Check 8: degree-2 Junctions whose two Pipes have identical attributes."""
    network = read_network(path)
    found = set()
    for code, pipes in _at(network).items():
        if network.nodes[code]["node_type"] == "Junction" and len(pipes) == 2:
            a, b = ([p[k] for k in MERGE_KEYS] for p in pipes)
            if a == b:
                found.add(("nodes", code))
    return found


CHECKS = {
    "PIPE_CLASS_ADJACENCY": pipe_class_adjacency,
    "NO_ZONE": no_zone,
    "PIPE_CROSSING": crossing_pipes,
    "CUSTOMER_FAR_FROM_PIPE": far_customers,
    "UNSUPPLIED_PIPE": unsupplied_pipes,
    "OPEN_ZONE_BOUNDARY": open_zone_boundaries,
    "NODE_WITHOUT_PIPES": nodes_without_pipes,
    "MERGEABLE_JUNCTION": mergeable_junctions,
}
