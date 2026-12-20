"""Turn a chain and its accepted Nodes into Pipes: split at every Node, endpoints exact."""

from collections.abc import Callable, Iterable

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import substring

from pdam_generator.attributes import hydrant_stub_spec
from pdam_generator.model import Network, Node, Pipe, PipeSpec
from pdam_generator.placement import HYDRANT, Candidate
from pdam_generator.roads import Chain, Coord
from pdam_generator.zoning import ZoneLocator

HYDRANT_STUB_M = 2.5


def rounded(point: Point) -> Coord:
    return round(point.x, 3), round(point.y, 3)


def accept(
    length: float, candidates: Iterable[Candidate], fits: Callable[[Candidate], bool]
) -> list[Candidate]:
    """Candidates in priority order, each kept if it is `gap` clear of the chain ends and of
    every Node already kept, and `fits`; returned in order along the chain."""
    kept: list[Candidate] = []
    for c in sorted(candidates, key=lambda c: (c.priority, c.position)):
        if not c.gap <= c.position <= length - c.gap:
            continue
        if any(abs(c.position - k.position) < c.gap for k in kept) or not fits(c):
            continue
        kept.append(c)
    return sorted(kept, key=lambda c: c.position)


def piece_coords(line: LineString, a: float, b: float, start: Coord, end: Coord) -> list[Coord]:
    """The chain between positions a and b, its ends set to the exact Node coordinates."""
    inner = [(round(x, 3), round(y, 3)) for x, y in substring(line, a, b).coords[1:-1]]
    coords = [start]
    for c in [*inner, end]:
        if c != coords[-1]:
            coords.append(c)
    return coords if len(coords) > 1 else [start, end]


class StubSite:
    """Finds room for a Hydrant 2.5 m off a Pipe: in the same Zone, crossing nothing."""

    def __init__(self, chains: list[Chain], locator: ZoneLocator) -> None:
        self.lines = [c.line for c in chains]
        self.tree = STRtree(self.lines)
        self.locator = locator

    def hydrant(self, line: LineString, position: float) -> Coord | None:
        tee = rounded(line.interpolate(position))
        a, b = line.interpolate(position - 0.5), line.interpolate(position + 0.5)
        dx, dy = b.x - a.x, b.y - a.y
        norm = (dx * dx + dy * dy) ** 0.5 or 1.0
        zone = self.locator.zone(Point(tee))
        for side in (1.0, -1.0):
            spot = (
                round(tee[0] - side * dy / norm * HYDRANT_STUB_M, 3),
                round(tee[1] + side * dx / norm * HYDRANT_STUB_M, 3),
            )
            if self.locator.zone(Point(spot)) != zone or not self._clear(LineString([tee, spot])):
                continue
            if self.locator.polygons[zone].contains(Point(spot).buffer(0.5)):
                return spot
        return None

    def _clear(self, stub: LineString) -> bool:
        start = Point(stub.coords[0])
        for i in self.tree.query(stub, predicate="intersects"):
            if not stub.intersection(self.lines[i]).equals(start):
                return False
        return True


def lay_chain(
    net: Network,
    chain: Chain,
    spec: PipeSpec,
    kept: list[Candidate],
    ends: tuple[int, int],
    stubs: StubSite,
) -> None:
    """Add the chain's Nodes and Pipes to `net`; `ends` are its start and end Node indices."""
    previous, at = ends[0], 0.0
    for c in kept:
        xy = rounded(chain.line.interpolate(c.position))
        node = Node("Junction", xy) if c.node == HYDRANT else c.node
        assert isinstance(node, Node)
        node.xy = xy
        here = net.add_node(node)
        coords = piece_coords(chain.line, at, c.position, net.nodes[previous].xy, xy)
        net.pipes.append(Pipe(previous, here, coords, spec))
        if c.node == HYDRANT:
            spot = stubs.hydrant(chain.line, c.position)
            assert spot is not None
            hydrant = Node("Hydrant", spot, spec.installation_year, attrs={"diameter_mm": 75})
            stub = net.add_node(hydrant)
            net.pipes.append(Pipe(here, stub, [xy, spot], hydrant_stub_spec(spec)))
        previous, at = here, c.position
    end_xy = net.nodes[ends[1]].xy
    coords = piece_coords(chain.line, at, chain.line.length, net.nodes[previous].xy, end_xy)
    net.pipes.append(Pipe(previous, ends[1], coords, spec))
