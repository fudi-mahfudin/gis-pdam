"""Asset Status mix: ~2% Planned extensions, ~1% Abandoned ACP each replaced (dummy-data.md)."""

from collections import Counter
from pathlib import Path

from tests.network_reader import read_network


def test_every_abandoned_pipe_is_old_acp_replaced_by_an_in_service_pipe(gpkg: Path) -> None:
    network = read_network(gpkg)
    in_service = {
        frozenset((p["start_node"], p["end_node"]))
        for p in network.pipes
        if p["asset_status"] == "In Service"
    }
    abandoned = [p for p in network.pipes if p["asset_status"] == "Abandoned"]
    assert abandoned
    for pipe in abandoned:
        assert pipe["material"] == "ACP"
        assert pipe["installation_year"] <= 1995
        assert frozenset((pipe["start_node"], pipe["end_node"])) in in_service


def test_planned_pipes_are_extensions_at_dead_ends(gpkg: Path) -> None:
    network = read_network(gpkg)
    degree = network.degree()
    planned = [p for p in network.pipes if p["asset_status"] == "Planned"]
    assert planned
    for pipe in planned:
        ends = [pipe["start_node"], pipe["end_node"]]
        tip = [e for e in ends if degree[e] == 1]
        assert tip, pipe["asset_code"]
        assert network.nodes[tip[0]]["asset_status"] == "Planned", pipe["asset_code"]
        assert pipe["installation_year"] is None


def test_karawaci_status_shares(karawaci_gpkg: Path) -> None:
    pipes = read_network(karawaci_gpkg).pipes
    share = Counter(p["asset_status"] for p in pipes)
    assert 0.015 <= share["Planned"] / len(pipes) <= 0.025
    assert 0.005 <= share["Abandoned"] / len(pipes) <= 0.015
