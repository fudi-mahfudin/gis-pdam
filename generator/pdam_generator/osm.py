"""Read a normalised OSM extract into kelurahan polygons, road lines, buildings and the
landuse where no Customer lives, in EPSG:32748."""

from dataclasses import dataclass
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import polygonize, unary_union

# OSM highway → Distribution Order (dummy-data.md § Pipes). `service` roads are skipped.
DISTRIBUTION_ORDER = {
    "trunk": "Primary",
    "primary": "Primary",
    "secondary": "Secondary",
    "tertiary": "Secondary",
    "residential": "Tertiary",
    "living_street": "Pelayanan",
}

# Non-residential landuse: no frontage point goes there (dummy-data.md § Customers).
EXCLUDED = {
    "landuse": {"industrial", "cemetery", "reservoir", "basin"},
    "natural": {"water"},
}

_TO_UTM = Transformer.from_crs(4326, 32748, always_xy=True)


@dataclass(frozen=True)
class Kelurahan:
    name: str
    polygon: MultiPolygon


@dataclass(frozen=True)
class Road:
    highway: str
    line: LineString
    name: str | None = None


@dataclass(frozen=True)
class Extract:
    kelurahan: list[Kelurahan]  # sorted by name
    roads: list[Road]  # the classes we pipe, by way id
    service_roads: list[Road]  # skipped for Pipes, but Customers live along them
    buildings: list[Polygon]  # by element id
    excluded: list[Polygon]  # non-residential landuse and water


def to_utm(lon: float, lat: float) -> tuple[float, float]:
    """EPSG:4326 → EPSG:32748, rounded to the millimetre so shared vertices stay identical."""
    x, y = _TO_UTM.transform(lon, lat)
    return round(x, 3), round(y, 3)


def _polygon(relation: dict[str, Any], ways: dict[int, list[tuple[float, float]]]) -> MultiPolygon:
    lines = [
        LineString(ways[m["ref"]])
        for m in relation["members"]
        if m["type"] == "way" and m.get("role") in ("outer", "") and m["ref"] in ways
    ]
    faces = unary_union(list(polygonize(unary_union(lines))))
    if isinstance(faces, Polygon):
        return MultiPolygon([faces])
    return MultiPolygon(list(faces.geoms)) if isinstance(faces, MultiPolygon) else MultiPolygon()


def _excluded(tags: dict[str, str]) -> bool:
    return any(tags.get(key) in values for key, values in EXCLUDED.items())


def _areas(
    elements: list[dict[str, Any]], coords: dict[int, list[tuple[float, float]]], keep: Any
) -> list[Polygon]:
    """Closed ways and multipolygon relations whose tags pass `keep`, as polygons."""
    found: list[Polygon] = []
    for e in elements:
        if not keep(e.get("tags", {})):
            continue
        if e["type"] == "way" and e["id"] in coords and len(coords[e["id"]]) >= 4:
            ring = coords[e["id"]]
            shape = Polygon(ring).buffer(0) if ring[0] == ring[-1] else Polygon()
            parts = [shape] if isinstance(shape, Polygon) else list(getattr(shape, "geoms", []))
        elif e["type"] == "relation":
            parts = list(_polygon(e, coords).geoms)
        else:
            continue
        found += [p for p in parts if isinstance(p, Polygon) and not p.is_empty]
    return found


def _roads(ways: dict[int, Any], coords: dict[int, Any], highways: Any) -> list[Road]:
    return [
        Road(w["tags"]["highway"], LineString(coords[way_id]), w["tags"].get("name"))
        for way_id, w in sorted(ways.items())
        if w.get("tags", {}).get("highway") in highways and len(coords[way_id]) > 1
    ]


def read_extract(doc: dict[str, Any], kecamatan_relation: int) -> Extract:
    """Kelurahan (admin_level 7) of the kecamatan relation, the road classes we pipe, service
    roads, buildings and excluded landuse."""
    nodes = {e["id"]: to_utm(e["lon"], e["lat"]) for e in doc["elements"] if e["type"] == "node"}
    ways = {
        e["id"]: e
        for e in doc["elements"]
        if e["type"] == "way" and all(n in nodes for n in e["nodes"])
    }
    coords = {way_id: [nodes[n] for n in w["nodes"]] for way_id, w in ways.items()}
    relations = {e["id"]: e for e in doc["elements"] if e["type"] == "relation"}
    kecamatan = _polygon(relations[kecamatan_relation], coords)
    kelurahan = []
    for relation in relations.values():
        if relation.get("tags", {}).get("admin_level") != "7":
            continue
        polygon = _polygon(relation, coords)
        if not polygon.is_empty and kecamatan.contains(polygon.representative_point()):
            kelurahan.append(Kelurahan(relation["tags"]["name"], polygon))
    elements = sorted(
        (e for e in doc["elements"] if e["type"] != "node"), key=lambda e: (e["type"], e["id"])
    )
    return Extract(
        sorted(kelurahan, key=lambda k: k.name),
        _roads(ways, coords, DISTRIBUTION_ORDER),
        _roads(ways, coords, {"service"}),
        _areas(elements, coords, lambda tags: "building" in tags),
        _areas(elements, coords, _excluded),
    )
