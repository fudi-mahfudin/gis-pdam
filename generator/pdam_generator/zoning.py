"""Where Pipes cross Zone boundaries, and which parts of the network each Zone holds.

A chain is cut where it crosses a boundary into intervals, each in one Zone. A *unit* is a
connected set of intervals in one Zone; units meet only at crossings. Every crossing gets a
boundary Node (a Closed Valve or a Bulk Meter, chosen in supply.py) placed ~1 m inside one
of the two Zones, so that the Node has an unambiguous Zone.
"""

import itertools
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from pdam_generator.osm import Kelurahan
from pdam_generator.roads import Chain, Coord

# Intervals shorter than this are a road clipping a boundary corner: they join their
# neighbour's Zone rather than get two boundary Nodes centimetres apart.
SLIVER_M = 3.0


@dataclass(frozen=True)
class Crossing:
    chain: int
    position: float  # where the boundary Node goes, metres along the chain
    before: int  # unit on the chain's start side
    after: int  # unit on the chain's end side


@dataclass(frozen=True)
class Zoning:
    crossings: list[Crossing]
    unit_zone: list[int]
    unit_length: list[float]
    vertex_unit: dict[Coord, int]


class ZoneLocator:
    """The Zone index of a point: the Zone containing it, else the nearest (lowest index)."""

    def __init__(self, kelurahan: list[Kelurahan]) -> None:
        self.polygons = [k.polygon for k in kelurahan]
        for polygon in self.polygons:
            shapely.prepare(polygon)
        self.boundaries = unary_union([p.boundary for p in self.polygons])

    def zone(self, point: Point) -> int:
        for index, polygon in enumerate(self.polygons):
            if polygon.contains(point):
                return index
        distances = [polygon.distance(point) for polygon in self.polygons]
        return distances.index(min(distances))


def _cuts(line: LineString, boundaries: object) -> list[float]:
    hit = line.intersection(boundaries)
    points: list[Point] = []
    for part in getattr(hit, "geoms", [hit]):
        if isinstance(part, Point):
            points.append(part)
        elif isinstance(part, LineString) and not part.is_empty:
            points += [Point(part.coords[0]), Point(part.coords[-1])]
    return sorted({line.project(p) for p in points if 0 < line.project(p) < line.length})


def intervals(chain: Chain, locator: ZoneLocator) -> list[tuple[float, float, int]]:
    """(from, to, Zone) along the chain, slivers folded into their neighbour, merged."""
    line = chain.line
    marks = [0.0, *_cuts(line, locator.boundaries), line.length]
    spans = list(itertools.pairwise(marks))
    zones = [locator.zone(line.interpolate((a + b) / 2)) for a, b in spans]
    short = [b - a < SLIVER_M for a, b in spans]
    if short[0]:
        zones[0] = locator.zone(Point(chain.start))
    if short[-1]:
        zones[-1] = locator.zone(Point(chain.end))
    for i in range(1, len(spans) - 1):
        if short[i]:
            zones[i] = zones[i - 1]
    merged: list[tuple[float, float, int]] = []
    for (a, b), zone in zip(spans, zones, strict=True):
        if merged and merged[-1][2] == zone:
            merged[-1] = (merged[-1][0], b, zone)
        else:
            merged.append((a, b, zone))
    return merged


class _Units:
    def __init__(self) -> None:
        self.parent: dict[object, object] = {}

    def find(self, key: object) -> object:
        while self.parent.setdefault(key, key) != key:
            key = self.parent[key]
        return key

    def join(self, a: object, b: object) -> None:
        self.parent[self.find(a)] = self.find(b)


def _boundary_position(parts: list[tuple[float, float, int]], k: int, length: float) -> float:
    """Boundary Node for the transition after interval k (k = -1: at the chain start)."""
    if k == -1:
        return min(1.5, (parts[0][1] - parts[0][0]) / 4)
    if k == len(parts) - 1:
        return length - min(1.5, (parts[-1][1] - parts[-1][0]) / 4)
    left, right = parts[k][1] - parts[k][0], parts[k + 1][1] - parts[k + 1][0]
    at = parts[k][1]
    return at + min(1.0, right / 4) if right >= left else at - min(1.0, left / 4)


class _Builder:
    def __init__(self, locator: ZoneLocator) -> None:
        self.locator = locator
        self.units = _Units()
        self.zone_of: dict[object, int] = {}
        self.length_of: dict[object, float] = {}
        self.transitions: list[tuple[int, float, object, object]] = []

    def vertex(self, vertex: Coord) -> tuple[object, int]:
        key = ("v", vertex)
        if key not in self.zone_of:
            self.zone_of[key] = self.locator.zone(Point(vertex))
            self.length_of[key] = 0.0
            self.units.find(key)
        return key, self.zone_of[key]

    def add(self, ci: int, chain: Chain) -> None:
        parts = intervals(chain, self.locator)
        keys: list[object] = [("i", ci, k) for k in range(len(parts))]
        for key, (a, b, zone) in zip(keys, parts, strict=True):
            self.zone_of[key], self.length_of[key] = zone, b - a
            self.units.find(key)
        length = chain.line.length
        for k, end_key, vertex in (
            (-1, keys[0], chain.start),
            (len(parts) - 1, keys[-1], chain.end),
        ):
            vkey, vzone = self.vertex(vertex)
            if self.zone_of[end_key] == vzone:
                self.units.join(end_key, vkey)
            else:
                pair = (vkey, end_key) if k == -1 else (end_key, vkey)
                self.transitions.append((ci, _boundary_position(parts, k, length), *pair))
        for k in range(len(parts) - 1):
            position = _boundary_position(parts, k, length)
            self.transitions.append((ci, position, keys[k], keys[k + 1]))

    def zoning(self) -> Zoning:
        index: dict[object, int] = {}
        for key in self.zone_of:
            index.setdefault(self.units.find(key), len(index))
        unit_zone = [0] * len(index)
        unit_length = [0.0] * len(index)
        for key, zone in self.zone_of.items():
            unit = index[self.units.find(key)]
            unit_zone[unit] = zone
            unit_length[unit] += self.length_of[key]
        crossings = [
            Crossing(ci, pos, index[self.units.find(a)], index[self.units.find(b)])
            for ci, pos, a, b in self.transitions
        ]
        vertex_unit = {
            key[1]: index[self.units.find(key)]
            for key in self.zone_of
            if isinstance(key, tuple) and key[0] == "v"
        }
        return Zoning(crossings, unit_zone, unit_length, vertex_unit)


def zone_network(chains: list[Chain], locator: ZoneLocator) -> Zoning:
    """Cut every chain into Zone intervals and group them into units joined by crossings."""
    builder = _Builder(locator)
    for ci, chain in enumerate(chains):
        builder.add(ci, chain)
    return builder.zoning()
