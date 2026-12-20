"""The generated network before it is written: Nodes, Pipes and Customers as plain records."""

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
    customers: list["Customer"] = field(default_factory=list)
    findings: list["Finding"] = field(default_factory=list)

    def add_node(self, node: Node) -> int:
        self.nodes.append(node)
        return len(self.nodes) - 1


@dataclass
class Customer:
    xy: Coord
    zone: int | None  # index of the Zone (kelurahan) holding it, None outside every Zone
    pipe: int = -1  # index into Network.pipes, set when it is connected
    # Customer attributes, named as the customers layer columns (customer_status, …).
    attrs: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Finding:
    """A deliberate Validation Report finding, listed in the manifest (dummy-data.md)."""

    check_code: str
    layer: str  # "nodes", "pipes" or "customers"
    index: int  # into that list of the Network
    note: str
