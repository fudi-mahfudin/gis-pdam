"""Roads → the road graph: clipped to the Zones, noded at every intersection, and cut into
chains (maximal runs between tees, dead ends and Distribution Order changes)."""

from collections import defaultdict
from dataclasses import dataclass

from shapely import STRtree
from shapely.geometry import LineString, MultiLineString
from shapely.ops import unary_union

from pdam_generator.osm import DISTRIBUTION_ORDER, Extract

Coord = tuple[float, float]
ORDERS = ("Primary", "Secondary", "Tertiary", "Pelayanan")
# Keep road-end Nodes 0.5 m inside the outer boundary, so each one lies in a Zone.
EDGE_INSET_M = 0.5


@dataclass(frozen=True)
class Piece:
    order: str
    coords: tuple[Coord, ...]


@dataclass(frozen=True)
class Chain:
    order: str
    line: LineString
    start: Coord
    end: Coord


def _rounded(line: LineString) -> tuple[Coord, ...]:
    coords: list[Coord] = []
    for x, y in line.coords:
        point = (round(x, 3), round(y, 3))
        if not coords or coords[-1] != point:
            coords.append(point)
    return tuple(coords)


def noded_pieces(extract: Extract) -> list[Piece]:
    """Road linework inside the Zones, split at every intersection, each with its order.

    Crossings with no shared OSM node (bridges) are noded too: a dataset with unintended
    validation check 3 findings would bury the deliberate ones (dummy-data.md § findings).
    """
    area = unary_union([k.polygon for k in extract.kelurahan]).buffer(-EDGE_INSET_M)
    parts, ranks = [], []
    for road in extract.roads:
        clipped = road.line.intersection(area)
        for line in getattr(clipped, "geoms", [clipped]):
            if isinstance(line, LineString) and not line.is_empty:
                parts.append(line)
                ranks.append(ORDERS.index(DISTRIBUTION_ORDER[road.highway]))
    tree = STRtree(parts)
    noded = unary_union(MultiLineString(parts))
    pieces = []
    for line in getattr(noded, "geoms", [noded]):
        coords = _rounded(line)
        if len(coords) < 2:
            continue
        near = tree.query(
            line.interpolate(0.5, normalized=True), predicate="dwithin", distance=0.01
        )
        pieces.append(Piece(ORDERS[min(ranks[i] for i in near)], coords))
    return pieces


def largest_component(pieces: list[Piece]) -> list[Piece]:
    """Only the pieces connected to the longest road network; islands could never be supplied."""
    parent: dict[Coord, Coord] = {}

    def find(c: Coord) -> Coord:
        while parent.setdefault(c, c) != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    for piece in pieces:
        parent[find(piece.coords[0])] = find(piece.coords[-1])
    length: dict[Coord, float] = defaultdict(float)
    for piece in pieces:
        length[find(piece.coords[0])] += LineString(piece.coords).length
    main = max(sorted(length), key=lambda root: length[root])
    return [p for p in pieces if find(p.coords[0]) == main]


def _incidence(pieces: list[Piece]) -> dict[Coord, list[tuple[int, int]]]:
    """Vertex → (piece index, 0 for its start or -1 for its end)."""
    incident: dict[Coord, list[tuple[int, int]]] = defaultdict(list)
    for i, piece in enumerate(pieces):
        incident[piece.coords[0]].append((i, 0))
        incident[piece.coords[-1]].append((i, -1))
    return incident


def _walk(
    pieces: list[Piece],
    first: tuple[int, int],
    incident: dict[Coord, list[tuple[int, int]]],
    stops: set[Coord],
) -> tuple[list[int], list[Coord]]:
    used: list[int] = []
    coords: list[Coord] = []
    index, end = first
    while True:
        used.append(index)
        run = pieces[index].coords if end == 0 else pieces[index].coords[::-1]
        coords.extend(run if not coords else run[1:])
        here = run[-1]
        if here in stops:
            return used, coords
        index, end = next((i, e) for i, e in incident[here] if i != index)


def chains(pieces: list[Piece], stops: set[Coord]) -> list[Chain]:
    """Chains between vertices that must hold a Node: tees, dead ends, order changes, `stops`."""
    incident = _incidence(pieces)
    breaks = set(stops)
    for vertex, ends in incident.items():
        if len(ends) != 2 or len({pieces[i].order for i, _ in ends}) > 1:
            breaks.add(vertex)
    seen: set[int] = set()
    result = []
    for vertex in sorted(breaks):
        for index, end in sorted(incident[vertex]):
            if index in seen:
                continue
            used, coords = _walk(pieces, (index, end), incident, breaks)
            seen.update(used)
            result.append(Chain(pieces[index].order, LineString(coords), coords[0], coords[-1]))
    return result
