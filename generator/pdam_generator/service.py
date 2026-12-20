"""Service Pipes (dummy-data.md § Customers): a Customer more than 25 m from a Distribution
Pipe joins a Service Pipe within 25 m of it, or gets a new one, run straight from the nearest
point of the network. The tee it leaves is a Junction; the Pipes are split there afterwards.

A straight line from a point to its nearest point on the network crosses no Pipe, so the
Service Pipes cross nothing; each one is still checked against every Pipe and stays inside
one Zone. Service tees get no isolating Valves (the tee rule applies to road tees).
"""

import itertools
import random
from collections import defaultdict
from dataclasses import replace

from shapely import STRtree
from shapely.geometry import LineString, MultiPolygon, Point
from shapely.ops import substring

from pdam_generator.layout import piece_coords, rounded
from pdam_generator.model import Network, Node, Pipe, PipeSpec

DIRECT_M = 25.0
# A Customer farther than this from every Pipe is not connected (the site is left unused).
MAX_SERVICE_M = 100.0
TEE_CLEARANCE_M = 1.0
END_SETBACK_M = 1.5
PIPE_CLEARANCE_M = 0.5
_CELL_M = 50.0


def eligible(net: Network, index: int) -> bool:
    """A Pipe a Customer may be on directly: In Service Distribution, not a Hydrant stub."""
    pipe = net.pipes[index]
    hydrant = "Hydrant" in (net.nodes[pipe.start].node_type, net.nodes[pipe.end].node_type)
    return (
        pipe.spec.pipe_class == "Distribution"
        and pipe.spec.asset_status == "In Service"
        and not hydrant
    )


def _twins(net: Network) -> set[int]:
    """In Service Pipes with an Abandoned Pipe between the same Nodes: they keep both ends."""
    abandoned = {
        frozenset((p.start, p.end)) for p in net.pipes if p.spec.asset_status == "Abandoned"
    }
    return {i for i, p in enumerate(net.pipes) if frozenset((p.start, p.end)) in abandoned}


class Services:
    """The network as it stands before Customers, plus the Service Pipes added so far."""

    def __init__(self, net: Network) -> None:
        self.net = net
        self.lines = [LineString(p.coords) for p in net.pipes]
        self.tree = STRtree(self.lines)
        self.teeable = [eligible(net, i) for i in range(len(net.pipes))]
        for i in _twins(net):
            self.teeable[i] = False
        self.direct = [i for i in range(len(net.pipes)) if eligible(net, i)]
        self.direct_tree = STRtree([self.lines[i] for i in self.direct])
        self.added: list[int] = []  # pipe indices of the Service Pipes
        self.grid: dict[tuple[int, int], list[int]] = defaultdict(list)
        self.zone: dict[int, int | None] = {}  # Service Pipe → the Zone of its Customers
        self.tees: dict[int, list[tuple[float, int]]] = defaultdict(list)

    def direct_distance(self, point: Point) -> float:
        nearest = self.direct_tree.query_nearest(point, max_distance=DIRECT_M + 1.0)
        return min(
            (self.lines[self.direct[int(i)]].distance(point) for i in nearest), default=float("inf")
        )

    def nearest(self, point: Point) -> tuple[int, float]:
        i = int(self.tree.query_nearest(point, all_matches=False)[0])
        return i, self.lines[i].distance(point)

    def _cells(self, line: LineString, margin: float) -> list[tuple[int, int]]:
        x0, y0, x1, y1 = line.bounds
        xs = range(int((x0 - margin) // _CELL_M), int((x1 + margin) // _CELL_M) + 1)
        ys = range(int((y0 - margin) // _CELL_M), int((y1 + margin) // _CELL_M) + 1)
        return [(x, y) for x in xs for y in ys]

    def _near_services(self, geom: LineString | Point, distance: float) -> list[int]:
        found = {
            i
            for cell in self._cells(LineString([geom.bounds[:2], geom.bounds[2:]]), distance)
            for i in self.grid[cell]
        }
        return sorted(
            i for i in found if LineString(self.net.pipes[i].coords).distance(geom) <= distance
        )

    def join(self, point: Point, zone: int | None) -> int | None:
        """The nearest Service Pipe within 25 m of `point` in the same Zone, if any."""
        near = [i for i in self._near_services(point, DIRECT_M) if self.zone[i] == zone]
        return min(
            near,
            key=lambda i: (LineString(self.net.pipes[i].coords).distance(point), i),
            default=None,
        )

    def clear(self, line: LineString, crossing: frozenset[int] = frozenset()) -> bool:
        """Whether `line`, after its first metre at the tee, keeps clear of every Pipe except
        those in `crossing` (a deliberate check 3 finding)."""
        body = substring(line, TEE_CLEARANCE_M, line.length)
        hits = self.tree.query(body, predicate="dwithin", distance=PIPE_CLEARANCE_M)
        if any(int(i) not in crossing for i in hits):
            return False
        return not self._near_services(body, PIPE_CLEARANCE_M)

    def tee_point(self, parent: int, point: Point) -> Point | None:
        """Where a Service Pipe leaves `parent` toward `point`: clear of the Pipe's ends."""
        line = self.lines[parent]
        if line.length < 2 * TEE_CLEARANCE_M:
            return None
        at = min(max(line.project(point), TEE_CLEARANCE_M), line.length - TEE_CLEARANCE_M)
        for position, node in self.tees[parent]:
            if abs(position - at) < TEE_CLEARANCE_M:
                return Point(self.net.nodes[node].xy)
        return Point(rounded(line.interpolate(at)))

    def tee_node(self, parent: int, tee: Point) -> int:
        """The Junction at `tee` on `parent`, created (and the split registered) if new."""
        at = self.lines[parent].project(tee)
        for _, node in self.tees[parent]:
            if self.net.nodes[node].xy == (tee.x, tee.y):
                return node
        node = self.net.add_node(Node("Junction", (tee.x, tee.y)))
        self.tees[parent].append((at, node))
        return node

    def add(self, parent: int, tee: Point, end: Point, zone: int | None, rng: random.Random) -> int:
        """A Service Pipe from `tee` on `parent` to a dead-end Junction at `end`."""
        start = self.tee_node(parent, tee)
        stop = self.net.add_node(Node("Junction", rounded(end)))
        year = self.net.pipes[parent].spec.installation_year or 2000
        spec = PipeSpec(
            "Service",
            None,
            rng.choices(["PVC", "HDPE", "GIP"], [6, 3, 1])[0],
            25,
            rng.randint(max(year, 1990), 2024),
        )
        if spec.material == "GIP":
            spec = replace(spec, installation_year=min(spec.installation_year or 2000, 2000))
        self.net.pipes.append(
            Pipe(start, stop, [self.net.nodes[start].xy, self.net.nodes[stop].xy], spec)
        )
        index = len(self.net.pipes) - 1
        self.added.append(index)
        self.zone[index] = zone
        for cell in self._cells(LineString(self.net.pipes[index].coords), 0.0):
            self.grid[cell].append(index)
        return index

    def toward(
        self, point: Point, zone: int, polygon: MultiPolygon, rng: random.Random
    ) -> int | None:
        """A new Service Pipe for a Customer at `point`, or None where none fits."""
        parent, distance = self.nearest(point)
        if not self.teeable[parent] or distance > MAX_SERVICE_M:
            return None
        tee = self.tee_point(parent, point)
        if tee is None or tee.distance(point) <= DIRECT_M:
            return None
        line = LineString([tee, point])
        end = line.interpolate(line.length - END_SETBACK_M)
        line = LineString([tee, end])
        if not (polygon.contains(line) and self.clear(line)):
            return None
        return self.add(parent, tee, end, zone, rng)


def split_at_tees(net: Network, tees: dict[int, list[tuple[float, int]]]) -> None:
    """Split every Pipe at its tee Junctions; the first piece keeps the Pipe's index."""
    for parent in sorted(tees):
        pipe = net.pipes[parent]
        line = LineString(pipe.coords)
        marks = sorted(tees[parent])
        ends = [(0.0, pipe.start), *marks, (line.length, pipe.end)]
        pieces = []
        for (a, na), (b, nb) in itertools.pairwise(ends):
            coords = piece_coords(line, a, b, net.nodes[na].xy, net.nodes[nb].xy)
            pieces.append(Pipe(na, nb, coords, pipe.spec))
        net.pipes[parent] = pieces[0]
        net.pipes.extend(pieces[1:])
