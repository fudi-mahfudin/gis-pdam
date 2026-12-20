"""Read a normalised OSM extract into kelurahan polygons and road lines in EPSG:32748."""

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

_TO_UTM = Transformer.from_crs(4326, 32748, always_xy=True)


@dataclass(frozen=True)
class Kelurahan:
    name: str
    polygon: MultiPolygon


@dataclass(frozen=True)
class Road:
    highway: str
    line: LineString


@dataclass(frozen=True)
class Extract:
    kelurahan: list[Kelurahan]  # sorted by name
    roads: list[Road]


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


def read_extract(doc: dict[str, Any], kecamatan_relation: int) -> Extract:
    """Kelurahan (admin_level 7) of the kecamatan relation and the road classes we pipe."""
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
    roads = [
        Road(w["tags"]["highway"], LineString(coords[way_id]))
        for way_id, w in sorted(ways.items())
        if w.get("tags", {}).get("highway") in DISTRIBUTION_ORDER and len(coords[way_id]) > 1
    ]
    return Extract(sorted(kelurahan, key=lambda k: k.name), roads)
