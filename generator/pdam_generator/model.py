"""The generated network before it is written: Nodes and Pipes as plain records."""

from dataclasses import dataclass, field

from pdam_generator.roads import Coord

IN_SERVICE = "In Service"


@dataclass(frozen=True)
class PipeSpec:
    """The attributes a Pipe takes from its chain (dummy-data.md § Pipes)."""

    pipe_class: str
    distribution_order: str | None
    material: str
    nominal_diameter_mm: int
    installation_year: int | None
    asset_status: str = IN_SERVICE


@dataclass
class Node:
    node_type: str
    xy: Coord
    installation_year: int | None = None
    asset_status: str = IN_SERVICE
    # Type-specific attributes, named as the nodes layer columns (valve_kind, …).
    attrs: dict[str, object] = field(default_factory=dict)


@dataclass
class Pipe:
    start: int  # index into Network.nodes
    end: int
    coords: list[Coord]
    spec: PipeSpec


@dataclass
class Network:
    nodes: list[Node] = field(default_factory=list)
    pipes: list[Pipe] = field(default_factory=list)

    def add_node(self, node: Node) -> int:
        self.nodes.append(node)
        return len(self.nodes) - 1
