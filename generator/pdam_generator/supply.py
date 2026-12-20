"""The supply side: where the Reservoir goes, and which Zone crossings stay open.

DMA behaviour (dummy-data.md § Valves): every crossing gets a Closed Valve except the open
ones chosen here. Opening runs outward from the Reservoir like Prim's algorithm, always
taking the open crossing nearest the Reservoir along the network, so the inflow points lie
on the shortest paths from it. The first entry into a Zone (and a second one into another
large unit of the same Zone) gets a Bulk Meter with that Zone as its Metered Zone; every
other open crossing (short road stretches across a boundary) gets a Bulk Meter with no
Metered Zone, so that no part of the network is left unsupplied.
"""

import heapq
import math
from collections import defaultdict
from dataclasses import dataclass

from shapely import STRtree
from shapely.geometry import LineString, Point

from pdam_generator.roads import Chain, Coord, Piece
from pdam_generator.zoning import ZoneLocator, Zoning

RESERVOIR_OFFSET_M = 30.0
# A unit this long is a real part of a Zone and may get the Zone's second metered inflow.
LARGE_UNIT_M = 300.0
MAX_METERED_INFLOWS = 2


@dataclass(frozen=True)
class Feed:
    reservoir: Coord
    attach: Coord  # the road vertex the Reservoir main joins (becomes a tee)
    boundary: Coord  # where the Transmission Pipe enters the Zones


def _clear(
    line: LineString, tree: STRtree, pieces: list[LineString], allowed: Point | None
) -> bool:
    for i in tree.query(line, predicate="intersects"):
        hit = line.intersection(pieces[i])
        if allowed is None or not hit.equals(allowed):
            return False
    return True


def _attach_points(pieces: list[Piece], source: Coord) -> list[Coord]:
    """Primary-main vertices that already join two road pieces, nearest the Source first."""
    degree: dict[Coord, int] = defaultdict(int)
    for piece in pieces:
        degree[piece.coords[0]] += 1
        degree[piece.coords[-1]] += 1
    ends = {c for p in pieces if p.order == "Primary" for c in (p.coords[0], p.coords[-1])}
    return sorted((c for c in ends if degree[c] >= 2), key=lambda c: (math.dist(c, source), c))


def _try_feed(
    attach: Coord, source: Coord, locator: ZoneLocator, obstacles: tuple[STRtree, list[LineString]]
) -> Feed | None:
    dx, dy = source[0] - attach[0], source[1] - attach[1]
    scale = RESERVOIR_OFFSET_M / math.hypot(dx, dy)
    reservoir = (round(attach[0] + dx * scale, 3), round(attach[1] + dy * scale, 3))
    zone = locator.polygons[locator.zone(Point(attach))]
    if not zone.buffer(-2.0).contains(Point(reservoir)):
        return None
    transmission = LineString([source, reservoir])
    entry = transmission.intersection(locator.boundaries)
    if not isinstance(entry, Point):
        return None
    tree, lines = obstacles
    main = LineString([reservoir, attach])
    if not (_clear(transmission, tree, lines, None) and _clear(main, tree, lines, Point(attach))):
        return None
    inside = transmission.interpolate(transmission.project(entry) + 1.0)
    return Feed(reservoir, attach, (round(inside.x, 3), round(inside.y, 3)))


def site_feed(pieces: list[Piece], locator: ZoneLocator, source: Coord) -> Feed:
    """The Reservoir 30 m off the Primary main nearest the Source, inside the same Zone, with
    straight Transmission and Reservoir-main Pipes that cross no other Pipe."""
    lines = [LineString(p.coords) for p in pieces]
    obstacles = (STRtree(lines), lines)
    for attach in _attach_points(pieces, source):
        feed = _try_feed(attach, source, locator, obstacles)
        if feed is not None:
            return feed
    raise ValueError("no Primary main has room for the Reservoir near the Source")


def distances(chains: list[Chain], origin: Coord) -> dict[Coord, float]:
    """Network distance (m) from `origin` to every chain end, over all chains."""
    graph: dict[Coord, list[tuple[float, Coord]]] = defaultdict(list)
    for chain in chains:
        graph[chain.start].append((chain.line.length, chain.end))
        graph[chain.end].append((chain.line.length, chain.start))
    best = {origin: 0.0}
    queue = [(0.0, origin)]
    while queue:
        dist, here = heapq.heappop(queue)
        if dist > best[here]:
            continue
        for length, there in graph[here]:
            if dist + length < best.get(there, math.inf):
                best[there] = dist + length
                heapq.heappush(queue, (dist + length, there))
    return best


class _Opening:
    """Prim's algorithm over units, keyed by network distance from the Reservoir."""

    def __init__(self, chains: list[Chain], zoning: Zoning, dist: dict[Coord, float]) -> None:
        self.chains, self.zoning, self.dist = chains, zoning, dist
        self.by_unit: dict[int, list[int]] = defaultdict(list)
        for i, crossing in enumerate(zoning.crossings):
            self.by_unit[crossing.before].append(i)
            self.by_unit[crossing.after].append(i)
        self.queue: list[tuple[float, int]] = []
        self.reached: set[int] = set()

    def reach(self, unit: int) -> None:
        self.reached.add(unit)
        for i in self.by_unit[unit]:
            c = self.zoning.crossings[i]
            chain = self.chains[c.chain]
            to_start = self.dist[chain.start] + c.position
            to_end = self.dist[chain.end] + chain.line.length - c.position
            heapq.heappush(self.queue, (min(to_start, to_end), i))


def open_crossings(
    chains: list[Chain], zoning: Zoning, feed_unit: int, dist: dict[Coord, float]
) -> dict[int, int | None]:
    """Crossing index → Metered Zone (or None) for every crossing that stays open.

    The Reservoir's own Zone already has one metered inflow: the Bulk Meter on its main.
    """
    metered = defaultdict(int, {zoning.unit_zone[feed_unit]: 1})
    opening = _Opening(chains, zoning, dist)
    opening.reach(feed_unit)
    opened: dict[int, int | None] = {}
    while opening.queue:
        _, i = heapq.heappop(opening.queue)
        c = zoning.crossings[i]
        target = c.after if c.before in opening.reached else c.before
        if target in opening.reached:
            continue
        zone = zoning.unit_zone[target]
        large = zoning.unit_length[target] >= LARGE_UNIT_M
        meters = metered[zone] == 0 or (large and metered[zone] < MAX_METERED_INFLOWS)
        opened[i] = zone if meters else None
        metered[zone] += int(meters)
        opening.reach(target)
    return opened
