"""A hand-made OSM document (not OSM data) shaped like the pinned Karawaci extract.

Three kelurahan side by side (West, Middle, East) inside one kecamatan, plus one kelurahan of
another kecamatan to the north that must be ignored. Coordinates are drawn in EPSG:32748
metres relative to ORIGIN and stored as lon/lat, like Overpass output. The road network has
a loop, dead ends, a road leaving the kecamatan, a skipped service road, a crossing with no
shared OSM node, a self-loop and a road that weaves across the Middle/East boundary.

Buildings: a row of houses on both sides of the y=150 road in West, and houses behind the
service road in Middle, too far from any road to connect directly. East has no buildings at
all (a building-poor kelurahan). A cemetery, a water body and an industrial estate sit where
frontage points would otherwise go.
"""

from typing import Any

from pyproj import Transformer

ORIGIN = (677_000.0, 9_317_000.0)
KECAMATAN_RELATION = 900
CUSTOMERS = 240
SOURCE_XY = (600.0, 1_000.0)

_TO_LONLAT = Transformer.from_crs(32748, 4326, always_xy=True)

# name -> ring (local metres); the rings share their edges exactly.
KELURAHAN: dict[str, list[tuple[int, int]]] = {
    "West": [(0, 0), (400, 0), (400, 800), (0, 800)],
    "Middle": [(400, 0), (800, 0), (800, 800), (400, 800)],
    "East": [(800, 0), (1200, 0), (1200, 800), (800, 800)],
}
NEIGHBOUR = [(0, 800), (1200, 800), (1200, 1100), (0, 1100)]

ROADS: list[tuple[str, list[tuple[float, float]]]] = [
    ("primary", [(-100, 700), (200, 700), (600, 700), (1300, 700)]),
    ("trunk", [(600, -100), (600, 300), (600, 500), (600, 700), (600, 900)]),
    ("tertiary", [(50, 300), (100, 300), (200, 300), (300, 300), (500, 300), (600, 300)]),
    ("tertiary", [(600, 300), (700, 300), (900, 300), (1100, 300), (1150, 300)]),
    ("secondary", [(200, 300), (200, 700)]),
    ("residential", [(100, 150), (300, 150), (500, 150), (700, 150), (900, 150), (1100, 150)]),
    ("living_street", [(300, 300), (300, 450)]),
    ("living_street", [(1000, 300), (1000, 500)]),
    ("service", [(700, 450), (790, 450)]),
    ("residential", [(600, 500), (780, 500), (830, 520), (830, 560), (780, 580), (700, 600)]),
    ("living_street", [(900, 150), (870, 100), (930, 100), (900, 150)]),
    ("residential", [(1050, 200), (1050, 400)]),
]
ROADS += [("residential", [(x, 150), (x, 300)]) for x in (100, 300, 500, 700, 900, 1100)]

ROAD_NAMES = {0: "Jalan Imam Bonjol", 5: "Jalan Melati", 8: "Gang Mawar"}


def _square(cx: float, cy: float, half: float) -> list[tuple[float, float]]:
    return [
        (cx - half, cy - half),
        (cx + half, cy - half),
        (cx + half, cy + half),
        (cx - half, cy + half),
    ]


BUILDINGS = [_square(x, y, 4.0) for x in range(110, 400, 20) for y in (165, 135)]
BUILDINGS += [_square(x, y, 4.0) for x in range(710, 790, 14) for y in (462, 438)]
EXCLUDED: list[tuple[dict[str, str], list[tuple[float, float]]]] = [
    ({"landuse": "cemetery"}, [(310, 320), (390, 320), (390, 440), (310, 440)]),
    ({"natural": "water"}, [(420, 160), (480, 160), (480, 240), (420, 240)]),
    ({"landuse": "industrial"}, [(1060, 180), (1190, 180), (1190, 290), (1060, 290)]),
]

# Road km per Distribution Order after clipping to the kecamatan, worked out by hand.
ROAD_KM = {
    "Primary": 1.2 + 0.8,  # primary 0..1200 at y=700, trunk 0..800 at x=600
    "Secondary": 1.1 + 0.4,  # the two tertiary halves, the secondary
    "Tertiary": 1.0 + 0.9 + 0.41016 + 0.2,  # y=150, six spurs, the weaving road, the bridge road
    "Pelayanan": 0.15 + 0.2 + 0.17662,  # two dead ends and the self-loop triangle
}


class _Builder:
    def __init__(self) -> None:
        self.elements: list[dict[str, Any]] = []
        self._node_ids: dict[tuple[float, float], int] = {}
        self._next = {"node": 1, "way": 1}

    def node(self, xy: tuple[float, float], shared: bool = True) -> int:
        if shared and xy in self._node_ids:
            return self._node_ids[xy]
        node_id = self._next_id("node")
        lon, lat = _TO_LONLAT.transform(ORIGIN[0] + xy[0], ORIGIN[1] + xy[1])
        self.elements.append({"type": "node", "id": node_id, "lat": lat, "lon": lon})
        if shared:
            self._node_ids[xy] = node_id
        return node_id

    def way(
        self, points: list[tuple[float, float]], tags: dict[str, str], shared: bool = True
    ) -> int:
        nodes = [self.node(p, shared) for p in points]
        way_id = self._next_id("way")
        self.elements.append({"type": "way", "id": way_id, "nodes": nodes, "tags": tags})
        return way_id

    def relation(self, rel_id: int, ways: list[int], tags: dict[str, str]) -> None:
        members = [{"type": "way", "ref": w, "role": "outer"} for w in ways]
        self.elements.append({"type": "relation", "id": rel_id, "members": members, "tags": tags})

    def _next_id(self, kind: str) -> int:
        value = self._next[kind]
        self._next[kind] += 1
        return value


def _boundary(b: _Builder, ring: list[tuple[int, int]]) -> list[int]:
    corners = [(float(x), float(y)) for x, y in ring]
    return [b.way([corners[i], corners[(i + 1) % 4]], {}) for i in range(4)]


def build() -> dict[str, Any]:
    """The fixture document in the normalised extract format."""
    b = _Builder()
    admin = {"boundary": "administrative", "type": "boundary"}
    outer = []
    for rel_id, (name, ring) in enumerate(KELURAHAN.items(), start=901):
        ways = _boundary(b, ring)
        outer += ways
        b.relation(rel_id, ways, {**admin, "admin_level": "7", "name": name})
    b.relation(KECAMATAN_RELATION, outer, {**admin, "admin_level": "6", "name": "Fixture"})
    b.relation(950, _boundary(b, NEIGHBOUR), {**admin, "admin_level": "7", "name": "North"})
    for index, (highway, points) in enumerate(ROADS):
        bridge = highway == "residential" and points[0] == (1050, 200)
        tags = {"highway": highway}
        if index in ROAD_NAMES:
            tags["name"] = ROAD_NAMES[index]
        b.way([(float(x), float(y)) for x, y in points], tags, not bridge)
    for house in BUILDINGS:
        b.way([*house, house[0]], {"building": "yes"})
    for landuse, area in EXCLUDED:
        outline = [(float(x), float(y)) for x, y in area]
        b.way([*outline, outline[0]], landuse)
    return {"elements": b.elements}
