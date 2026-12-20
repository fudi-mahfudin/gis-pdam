"""The nodes and pipes layers read back as a graph, for the [gen] invariants."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tests.gpkg_reader import read_layer


@dataclass(frozen=True)
class NetworkLayers:
    nodes: dict[str, dict[str, Any]]  # by Asset Code
    pipes: list[dict[str, Any]]

    def degree(self) -> Counter[str]:
        counts: Counter[str] = Counter()
        for pipe in self.pipes:
            counts[pipe["start_node"]] += 1
            counts[pipe["end_node"]] += 1
        return counts


def read_network(path: Path) -> NetworkLayers:
    nodes = {n["asset_code"]: n for n in read_layer(path, "nodes")}
    return NetworkLayers(nodes, read_layer(path, "pipes"))
