"""Connection (dummy-data.md § Customers): within 25 m of a Distribution Pipe a Customer is
on it directly; further away it shares a Service Pipe (25-50 mm) run from the network."""

from collections import defaultdict
from pathlib import Path

from tests.gpkg_reader import read_layer
from tests.manifest import manifest
from tests.network_reader import read_network


def test_customers_are_within_25_m_of_their_pipe(gpkg: Path) -> None:
    pipes = {p["asset_code"]: p for p in read_layer(gpkg, "pipes")}
    deliberate = manifest(gpkg)
    for c in read_layer(gpkg, "customers"):
        if ("customers", c["nomor_sambungan"]) in deliberate:
            continue
        assert pipes[c["pipe"]]["geom"].distance(c["geom"]) <= 25.0, c["nomor_sambungan"]


def test_service_pipes_branch_off_a_distribution_pipe_and_end_in_a_junction(gpkg: Path) -> None:
    network = read_network(gpkg)
    at: dict[str, list[dict[str, object]]] = defaultdict(list)
    for pipe in network.pipes:
        at[pipe["start_node"]].append(pipe)
        at[pipe["end_node"]].append(pipe)
    deliberate = manifest(gpkg)
    service = [p for p in network.pipes if p["pipe_class"] == "Service"]
    assert service
    for pipe in service:
        assert 25 <= pipe["nominal_diameter_mm"] <= 50
        assert pipe["distribution_order"] is None
        tee, end = network.nodes[pipe["start_node"]], network.nodes[pipe["end_node"]]
        assert (tee["node_type"], end["node_type"]) == ("Junction", "Junction")
        assert len(at[pipe["end_node"]]) == 1
        if ("pipes", pipe["asset_code"]) not in deliberate:
            classes = {p["pipe_class"] for p in at[pipe["start_node"]] if p is not pipe}
            # Two Service Pipes may leave the same tee.
            assert "Distribution" in classes <= {"Distribution", "Service"}, pipe["asset_code"]


def test_every_service_pipe_serves_customers(gpkg: Path) -> None:
    served = {c["pipe"] for c in read_layer(gpkg, "customers")}
    for pipe in read_layer(gpkg, "pipes"):
        if pipe["pipe_class"] == "Service":
            assert pipe["asset_code"] in served


def test_karawaci_has_a_few_hundred_service_pipes(karawaci_gpkg: Path) -> None:
    service = [p for p in read_layer(karawaci_gpkg, "pipes") if p["pipe_class"] == "Service"]
    assert 100 <= len(service) <= 900
