"""Acceptance: every Pipe endpoint coincides with a Node, degrees match the node-type rules,
every tee is a Junction (checked in Python, no DB)."""

from pathlib import Path

from shapely import STRtree

from tests.manifest import manifest
from tests.network_reader import read_network

# schema.md § Node: (minimum, maximum) Pipes per node type.
DEGREE = {
    "Junction": (1, None),
    "Valve": (2, 2),
    "Hydrant": (1, 1),
    "Bulk Meter": (2, 2),
    "Pump": (2, 2),
    "Reservoir": (1, None),
    "Source": (1, None),
}


def test_every_pipe_endpoint_is_exactly_its_start_and_end_node(gpkg: Path) -> None:
    network = read_network(gpkg)
    for pipe in network.pipes:
        coords = pipe["geom"].coords
        assert coords[0] == network.nodes[pipe["start_node"]]["geom"].coords[0], pipe["asset_code"]
        assert coords[-1] == network.nodes[pipe["end_node"]]["geom"].coords[0], pipe["asset_code"]
        assert pipe["start_node"] != pipe["end_node"], pipe["asset_code"]


def test_node_degrees_match_their_type(gpkg: Path) -> None:
    network = read_network(gpkg)
    degree = network.degree()
    orphans = manifest(gpkg, "NODE_WITHOUT_PIPES")
    for code, node in network.nodes.items():
        if ("nodes", code) in orphans:
            continue
        low, high = DEGREE[node["node_type"]]
        assert degree[code] >= low, (code, degree[code])
        assert high is None or degree[code] <= high, (code, degree[code])


def test_every_tee_is_a_junction(gpkg: Path) -> None:
    network = read_network(gpkg)
    tees = [code for code, d in network.degree().items() if d >= 3]
    assert tees
    assert {network.nodes[code]["node_type"] for code in tees} <= {
        "Junction",
        "Reservoir",
        "Source",
    }


def test_nodes_sit_apart(gpkg: Path) -> None:
    """Two Nodes within 1 cm would be one Node to the DB (rule 2 tolerance)."""
    points = [n["geom"] for n in read_network(gpkg).nodes.values()]
    tree = STRtree(points)
    for i, point in enumerate(points):
        assert list(tree.query(point, predicate="dwithin", distance=0.05)) == [i]


def test_pipes_cross_only_at_nodes(gpkg: Path) -> None:
    """No unintended validation check 3 findings: the deliberate ones are in the manifest."""
    pipes = read_network(gpkg).pipes
    deliberate = manifest(gpkg, "PIPE_CROSSING")
    lines = [p["geom"] for p in pipes]
    tree = STRtree(lines)
    for i, line in enumerate(lines):
        for j in tree.query(line, predicate="crosses"):
            pair = {("pipes", pipes[i]["asset_code"]), ("pipes", pipes[int(j)]["asset_code"])}
            if pair <= deliberate:
                continue
            raise AssertionError(f"{pipes[i]['asset_code']} crosses {pipes[int(j)]['asset_code']}")


def test_degree_two_junctions_join_pipes_that_differ(gpkg: Path) -> None:
    """No unintended validation check 8 findings (identical Pipes that should be merged)."""
    network = read_network(gpkg)
    deliberate = manifest(gpkg, "MERGEABLE_JUNCTION")
    keys = ("pipe_class", "distribution_order", "material", "nominal_diameter_mm", "asset_status")
    at: dict[str, list[tuple[object, ...]]] = {}
    for pipe in network.pipes:
        for end in (pipe["start_node"], pipe["end_node"]):
            at.setdefault(end, []).append(tuple(pipe[k] for k in keys))
    for code, attrs in at.items():
        if network.nodes[code]["node_type"] == "Junction" and len(attrs) == 2:
            if ("nodes", code) in deliberate:
                continue
            assert attrs[0] != attrs[1], code
