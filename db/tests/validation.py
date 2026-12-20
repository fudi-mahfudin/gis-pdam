"""A small network that holds no Validation Report finding, for the check tests to break.

Coordinates are metres from ORIGIN (db/tests/network.py). Zone A is x 0-200, Zone B x 200-400,
both y 0-200:

    Zone A (x 0-200)                                 | Zone B (x 200-400)
                          J5 (150,190)               |
                         /                           |
                J2 (100,150) ----------- Closed VC (199,150) ------- J6 (300,150)
                 |                                   |                  |
                 |  C1 (110,100), a Customer on J1-J2|                  |
                 |                                   |                  |
    RSV (10,50) - J1 (100,50) ----------- BMT (199,50) ------------- J3 (300,50)
     |                                               |
    SRC (10,10), Transmission to the Reservoir       |

The Bulk Meter and the normally closed Valve sit 1 m inside Zone A, as the generator places
boundary Nodes, so each Pipe runs more than 3 m into one Zone only. J6 is fed round through
the Bulk Meter. J1 and J2 have three Pipes, J5 is a dead end, and J3 and J6 join a Secondary
to a Tertiary Pipe (the unnamed Pipes), so no Junction is mergeable.
"""

from dataclasses import dataclass, field
from typing import Any

import psycopg

from .network import ORIGIN, add_customer, add_node, add_pipe, point

SECONDARY = {"distribution_order": "Secondary", "nominal_diameter_mm": 150}


def add_zone(db: psycopg.Connection, code: str, xmin: float, xmax: float) -> None:
    x0, y0 = ORIGIN
    db.execute(
        "INSERT INTO network.zones (code, name, supply_zone, geom) VALUES"
        " (%s, %s, 'Zona 1', st_multi(st_makeenvelope(%s, %s, %s, %s, 32748)))",
        (code, code, x0 + xmin, y0, x0 + xmax, y0 + 200),
    )


@dataclass
class Clean:
    """The ids of the network's Nodes and Pipes by name (a Pipe is named by its two Nodes)."""

    nodes: dict[str, int] = field(default_factory=dict)
    pipes: dict[str, int] = field(default_factory=dict)


def build(db: psycopg.Connection) -> Clean:
    add_zone(db, "ZN-A", 0, 200)
    add_zone(db, "ZN-B", 200, 400)
    net = Clean()
    n = net.nodes
    n["SRC"] = add_node(db, "Source", 10, 10, name="IPA")
    n["RSV"] = add_node(db, "Reservoir", 10, 50)
    for name, x, y in [("J1", 100, 50), ("J2", 100, 150), ("J3", 300, 50), ("J5", 150, 190)]:
        n[name] = add_node(db, "Junction", x, y)
    n["J6"] = add_node(db, "Junction", 300, 150)
    n["BMT"] = add_node(db, "Bulk Meter", 199, 50)
    n["VC"] = add_node(db, "Valve", 199, 150, normal_position="Closed")
    transmission = {"pipe_class": "Transmission", "distribution_order": None}
    edges: list[tuple[str, str, dict[str, Any]]] = [
        ("SRC", "RSV", transmission | {"material": "DCIP", "nominal_diameter_mm": 600}),
        ("RSV", "J1", {"distribution_order": "Primary", "nominal_diameter_mm": 300}),
        ("J1", "J2", SECONDARY),
        ("J2", "J5", {}),
        ("J2", "VC", SECONDARY),
        ("VC", "J6", SECONDARY),
        ("J1", "BMT", SECONDARY),
        ("BMT", "J3", SECONDARY),
        ("J3", "J6", {}),
    ]
    for a, b, attrs in edges:
        pipe_between(db, net, a, b, **attrs)
    add_customer(db, net.pipes["J1-J2"], "C1", geom=point(110, 100))
    return net


def node(
    db: psycopg.Connection, net: Clean, name: str, node_type: str, x: float, y: float, **attrs: Any
) -> int:
    """Add a Node to the network under `name`."""
    net.nodes[name] = add_node(db, node_type, x, y, **attrs)
    return net.nodes[name]


def coords(db: psycopg.Connection, node_id: int) -> tuple[float, float]:
    row = db.execute(
        "SELECT st_x(geom), st_y(geom) FROM network.nodes WHERE id = %s", (node_id,)
    ).fetchone()
    assert row is not None
    return row[0] - ORIGIN[0], row[1] - ORIGIN[1]


def pipe_between(db: psycopg.Connection, net: Clean, a: str, b: str, **attrs: Any) -> int:
    """A straight Pipe between two named Nodes."""
    start, end = net.nodes[a], net.nodes[b]
    net.pipes[f"{a}-{b}"] = add_pipe(db, start, end, coords(db, start), coords(db, end), **attrs)
    return net.pipes[f"{a}-{b}"]


def found(db: psycopg.Connection, net: Clean, check_code: str) -> set[str]:
    """The names (as in `net`) of the features `check_code` reports; a Customer by Nomor
    Sambungan."""
    names = {("nodes", i): name for name, i in net.nodes.items()}
    names |= {("pipes", i): name for name, i in net.pipes.items()}
    rows = db.execute(
        "SELECT feature->>'layer', (feature->>'id')::bigint, feature->>'code'"
        " FROM network.validation_report() WHERE check_code = %s",
        (check_code,),
    ).fetchall()
    return {str(names.get((layer, i), code)) for layer, i, code in rows}
