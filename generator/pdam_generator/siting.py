"""Where Customers can stand (dummy-data.md § Customers): OSM building centroids first, then
frontage points along residential and living_street roads, and how many each kelurahan gets.

The quota of a kelurahan is its share of the residential + living_street road length with
seeded noise of ±25%: after normalising to the area total, every kelurahan stays within the
±30% of the S4 acceptance line.
"""

import math
import random
from dataclasses import dataclass

from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon

from pdam_generator.osm import Extract
from pdam_generator.roads import Coord

FRONTAGE_HIGHWAYS = ("residential", "living_street")
QUOTA_NOISE = 0.25
SPACING_M = (8.0, 12.0)
SETBACK_M = (10.0, 20.0)
# A frontage point keeps this clear of buildings, of other roads and of other sites.
BUILDING_CLEARANCE_M = 1.0
ROAD_CLEARANCE_M = 6.0
SITE_CLEARANCE_M = 5.0


@dataclass(frozen=True)
class Site:
    xy: Coord
    building: bool  # a building centroid, else a frontage point


def frontage_road_m(extract: Extract) -> list[float]:
    """Residential + living_street road metres inside each kelurahan."""
    roads = [r.line for r in extract.roads if r.highway in FRONTAGE_HIGHWAYS]
    return [sum(line.intersection(k.polygon).length for line in roads) for k in extract.kelurahan]


def quotas(extract: Extract, total: int, rng: random.Random) -> list[int]:
    """Customers per kelurahan summing to `total` (largest remainder)."""
    weights = [m * (1 + rng.uniform(-QUOTA_NOISE, QUOTA_NOISE)) for m in frontage_road_m(extract)]
    exact = [total * w / sum(weights) for w in weights]
    counts = [math.floor(x) for x in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: (counts[i] - exact[i], i))
    for i in by_remainder[: total - sum(counts)]:
        counts[i] += 1
    return counts


def _rounded(point: Point) -> Coord:
    return round(point.x, 3), round(point.y, 3)


def _building_point(building: Polygon) -> Point:
    centroid = building.centroid
    return centroid if building.contains(centroid) else building.representative_point()


class Ground:
    """Where a Customer that is not a building site may stand: clear of every building and
    outside the excluded landuse. Every placement path that is not a building site asks it."""

    def __init__(self, extract: Extract) -> None:
        self.buildings = STRtree(extract.buildings)
        self.excluded = STRtree(extract.excluded)

    def open(self, point: Point) -> bool:
        if len(self.buildings.query(point, predicate="dwithin", distance=BUILDING_CLEARANCE_M)):
            return False
        return not len(self.excluded.query(point, predicate="intersects"))


class _Frontage:
    """Frontage points along one road at a time, kept only where a Customer could live."""

    def __init__(self, extract: Extract) -> None:
        self.ground = Ground(extract)
        self.roads = STRtree([r.line for r in [*extract.roads, *extract.service_roads]])
        self.taken: dict[tuple[int, int], list[Point]] = {}

    def _cell(self, point: Point) -> tuple[int, int]:
        return int(point.x // SITE_CLEARANCE_M), int(point.y // SITE_CLEARANCE_M)

    def take(self, point: Point) -> bool:
        """Whether `point` is clear of sites already taken; if so it is taken."""
        cx, cy = self._cell(point)
        near = [
            p
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for p in self.taken.get((cx + dx, cy + dy), [])
        ]
        if any(point.distance(p) < SITE_CLEARANCE_M for p in near):
            return False
        self.taken.setdefault((cx, cy), []).append(point)
        return True

    def fits(self, point: Point) -> bool:
        if not self.ground.open(point):
            return False
        return not len(self.roads.query(point, predicate="dwithin", distance=ROAD_CLEARANCE_M))

    def along(self, line: LineString, rng: random.Random) -> list[Point]:
        points = []
        at = rng.uniform(*SPACING_M) / 2
        while at < line.length:
            a, b = (
                line.interpolate(max(at - 0.5, 0.0)),
                line.interpolate(min(at + 0.5, line.length)),
            )
            norm = math.hypot(b.x - a.x, b.y - a.y) or 1.0
            here = line.interpolate(at)
            for side in (1.0, -1.0):
                back = side * rng.uniform(*SETBACK_M) / norm
                point = Point(here.x - (b.y - a.y) * back, here.y + (b.x - a.x) * back)
                if self.fits(point) and self.take(point):
                    points.append(point)
            at += rng.uniform(*SPACING_M)
        return points


def _zone_of(polygons: list[Polygon], tree: STRtree, point: Point) -> int | None:
    hits = sorted(int(i) for i in tree.query(point, predicate="within"))
    return hits[0] if hits else None


def sites(extract: Extract, rng: random.Random) -> list[list[Site]]:
    """Per kelurahan: its building sites in random order, then its frontage points in random
    order. Taking the first n gives buildings first and frontage fill after."""
    polygons = [k.polygon for k in extract.kelurahan]
    tree = STRtree(polygons)
    buildings: list[list[Site]] = [[] for _ in polygons]
    frontage: list[list[Site]] = [[] for _ in polygons]
    finder = _Frontage(extract)
    for building in extract.buildings:
        point = _building_point(building)
        zone = _zone_of(polygons, tree, point)
        if zone is not None:
            finder.take(point)
            buildings[zone].append(Site(_rounded(point), True))
    for road in extract.roads:
        if road.highway in FRONTAGE_HIGHWAYS:
            for point in finder.along(road.line, rng):
                zone = _zone_of(polygons, tree, point)
                if zone is not None:
                    frontage[zone].append(Site(_rounded(point), False))
    for zone_sites in (*buildings, *frontage):
        rng.shuffle(zone_sites)
    return [b + f for b, f in zip(buildings, frontage, strict=True)]
