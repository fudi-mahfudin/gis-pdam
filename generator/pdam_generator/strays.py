"""Deliberate findings that need no tee, seeded once the Pipes are split and every Customer
is on its Pipe: features outside every Zone (check 2), Customers far from their Pipe
(check 4), an In Service Pipe the Source cannot reach (check 5) and Nodes with no Pipes
(check 7)."""

import random

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from pdam_generator.model import Customer, Finding, Network, Node, Pipe, PipeSpec
from pdam_generator.service import DIRECT_M, eligible
from pdam_generator.siting import Ground
from pdam_generator.zoning import ZoneLocator

FAR_M = (60.0, 150.0)
FAR_COUNT = 2
OUTSIDE_M = 8.0
LONE_PIPE_M = 20.0
LONE_CLEARANCE_M = 30.0
ORPHAN_CLEARANCE_M = 15.0
TRIES = 5000


class _Strays:
    def __init__(
        self, net: Network, locator: ZoneLocator, ground: Ground, rng: random.Random
    ) -> None:
        self.net, self.locator, self.ground, self.rng = net, locator, ground, rng
        self.pipes = [i for i in range(len(net.pipes)) if eligible(net, i)]
        self.lines = [LineString(net.pipes[i].coords) for i in self.pipes]
        self.tree = STRtree(self.lines)
        self.everything = STRtree([LineString(p.coords) for p in net.pipes])
        self.placed: list[Point] = []

    def _nearest(self, point: Point, within: float) -> int | None:
        hits = self.tree.query_nearest(point, max_distance=within, all_matches=False)
        return self.pipes[int(hits[0])] if len(hits) else None

    def outside(self) -> list[Finding]:
        """The Source lies outside the Zones by design (its Transmission Pipe runs 1 m into a
        Zone, which is then its Zone); one Customer just outside the area is added."""
        found = [
            Finding("NO_ZONE", "nodes", i, "The Source lies outside every Zone")
            for i, n in enumerate(self.net.nodes)
            if n.node_type == "Source"
        ]
        area = unary_union(self.locator.polygons)
        ring = area.buffer(OUTSIDE_M).boundary
        marks = [ring.interpolate(d) for d in range(0, int(ring.length), 25)]
        self.rng.shuffle(marks)
        for mark in marks:
            pipe = self._nearest(mark, DIRECT_M)
            if pipe is not None and not area.buffer(1.0).contains(mark) and self.ground.open(mark):
                self.net.customers.append(
                    Customer((round(mark.x, 3), round(mark.y, 3)), None, pipe)
                )
                note = "Customer outside every Zone"
                found.append(Finding("NO_ZONE", "customers", len(self.net.customers) - 1, note))
                break
        return found

    def far(self) -> list[Finding]:
        """Customers put on a Pipe 60-150 m away in their own Zone, though a nearer one exists."""
        found = []
        order = list(range(len(self.net.customers)))
        self.rng.shuffle(order)
        for i in order:
            customer = self.net.customers[i]
            if (
                customer.zone is None
                or self.net.pipes[customer.pipe].spec.pipe_class != "Distribution"
            ):
                continue
            point = Point(customer.xy)
            polygon = self.locator.polygons[customer.zone]
            near = sorted(
                int(j) for j in self.tree.query(point, predicate="dwithin", distance=FAR_M[1])
            )
            options = [
                (self.lines[j].distance(point), self.pipes[j])
                for j in near
                if self.lines[j].distance(point) >= FAR_M[0]
                and polygon.contains(self.lines[j].centroid)
            ]
            if options:
                customer.pipe = min(options)[1]
                found.append(
                    Finding(
                        "CUSTOMER_FAR_FROM_PIPE",
                        "customers",
                        i,
                        "Customer more than 50 m from its Pipe",
                    )
                )
            if len(found) == FAR_COUNT:
                break
        return found

    def _clear_spot(self, clearance: float, length: float = 0.0) -> tuple[Point, Point] | None:
        """A random spot inside a Zone, `clearance` from every Pipe and every stray placed."""
        x0, y0, x1, y1 = unary_union(self.locator.polygons).bounds
        for _ in range(TRIES):
            a = Point(round(self.rng.uniform(x0, x1), 3), round(self.rng.uniform(y0, y1), 3))
            b = Point(a.x + length, a.y)
            segment = LineString([a, b]) if length else a
            if not any(p.buffer(-2.0).contains(segment) for p in self.locator.polygons):
                continue
            if len(self.everything.query(segment, predicate="dwithin", distance=clearance)):
                continue
            if any(segment.distance(p) < clearance for p in self.placed):
                continue
            self.placed += [a, b]
            return a, b
        return None

    def lone_pipe(self) -> list[Finding]:
        """An In Service Pipe between two Junctions, connected to nothing."""
        spot = self._clear_spot(LONE_CLEARANCE_M, LONE_PIPE_M)
        if spot is None:
            return []
        ends = [self.net.add_node(Node("Junction", (p.x, p.y), 2015)) for p in spot]
        spec = PipeSpec("Distribution", "Tertiary", "PVC", 100, 2015)
        self.net.pipes.append(Pipe(ends[0], ends[1], [(p.x, p.y) for p in spot], spec))
        note = "In Service Pipe not connected to the network"
        return [Finding("UNSUPPLIED_PIPE", "pipes", len(self.net.pipes) - 1, note)]

    def orphans(self) -> list[Finding]:
        """A Valve and a Hydrant left with no Pipes."""
        found = []
        hydrant: dict[str, object] = {"diameter_mm": 75}
        valve: dict[str, object] = {
            "valve_kind": "Gate",
            "normal_position": "Open",
            "operable": True,
            "diameter_mm": 100,
        }
        for node_type, attrs in (("Valve", valve), ("Hydrant", hydrant)):
            spot = self._clear_spot(ORPHAN_CLEARANCE_M)
            if spot is None:
                continue
            node = Node(node_type, (spot[0].x, spot[0].y), 2010, attrs=attrs)
            index = self.net.add_node(node)
            found.append(
                Finding("NODE_WITHOUT_PIPES", "nodes", index, f"{node_type} with no Pipes")
            )
        return found


def seed(net: Network, locator: ZoneLocator, ground: Ground, rng: random.Random) -> None:
    strays = _Strays(net, locator, ground, rng)
    net.findings += [*strays.outside(), *strays.far(), *strays.lone_pipe(), *strays.orphans()]
