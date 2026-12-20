"""Acceptance: Customers per kelurahan, where they stand, and the Pipe they are on."""

from collections import Counter
from pathlib import Path

import pytest
from shapely import STRtree
from shapely.geometry import Point, Polygon

from pdam_generator.osm import Extract
from tests.gpkg_reader import read_layer

FRONTAGE_HIGHWAYS = ("residential", "living_street")


def frontage_road_m(extract: Extract) -> dict[str, float]:
    """Residential + living_street road length inside each kelurahan, from the OSM input."""
    return {
        k.name: sum(
            r.line.intersection(k.polygon).length
            for r in extract.roads
            if r.highway in FRONTAGE_HIGHWAYS
        )
        for k in extract.kelurahan
    }


def building_site(building: Polygon) -> Point:
    """Where a building's Customer stands: its centroid, or a point on its surface if the
    centroid falls outside it."""
    centroid = building.centroid
    return centroid if building.contains(centroid) else building.representative_point()


def customers_per_zone(path: Path) -> Counter[str]:
    zones = read_layer(path, "zones")
    counts: Counter[str] = Counter()
    for customer in read_layer(path, "customers"):
        for zone in zones:
            if zone["geom"].contains(customer["geom"]):
                counts[zone["name"]] += 1
    return counts


def test_every_kelurahan_gets_customers_in_proportion_to_its_frontage_roads(
    dataset: tuple[Path, Extract],
) -> None:
    path, extract = dataset
    road_m = frontage_road_m(extract)
    counts = customers_per_zone(path)
    total, total_m = sum(counts.values()), sum(road_m.values())
    for name, metres in road_m.items():
        expected = total * metres / total_m
        assert counts[name] == pytest.approx(expected, rel=0.30), name


def test_karawaci_has_15_to_17_thousand_customers(karawaci: tuple[Path, Extract]) -> None:
    assert 15_000 <= len(read_layer(karawaci[0], "customers")) <= 17_000


def test_a_kelurahan_without_buildings_still_gets_its_customers(
    fixture: tuple[Path, Extract],
) -> None:
    path, extract = fixture
    east = next(k.polygon for k in extract.kelurahan if k.name == "East")
    assert not any(east.intersects(b) for b in extract.buildings)
    assert customers_per_zone(path)["East"] > 0
    assert all(isinstance(c["geom"], Point) for c in read_layer(path, "customers"))


def test_no_frontage_point_lies_in_a_building_or_non_residential_landuse(
    dataset: tuple[Path, Extract],
) -> None:
    """A Customer inside a building stands at that building's centroid (or, for a building
    whose centroid falls outside it, a point on its surface); every other one is a frontage
    point and lies in no building and no excluded landuse."""
    path, extract = dataset
    buildings = STRtree(extract.buildings)
    excluded = STRtree(extract.excluded)
    frontage = 0
    for customer in read_layer(path, "customers"):
        point = customer["geom"]
        inside = [extract.buildings[int(i)] for i in buildings.query(point, predicate="within")]
        if inside:
            assert any(point.distance(building_site(b)) < 0.01 for b in inside), point
            continue
        frontage += 1
        assert not len(excluded.query(point, predicate="within")), customer["nomor_sambungan"]
    assert frontage > 0


def test_every_customer_is_on_a_distribution_or_service_pipe(gpkg: Path) -> None:
    pipes = {p["asset_code"]: p for p in read_layer(gpkg, "pipes")}
    for customer in read_layer(gpkg, "customers"):
        assert pipes[customer["pipe"]]["pipe_class"] in ("Distribution", "Service")


def test_active_and_temporarily_closed_customers_are_on_in_service_pipes(gpkg: Path) -> None:
    """Rule 7, respected by construction."""
    pipes = {p["asset_code"]: p for p in read_layer(gpkg, "pipes")}
    for customer in read_layer(gpkg, "customers"):
        if customer["customer_status"] in ("Active", "Temporarily Closed"):
            pipe = pipes[customer["pipe"]]
            assert pipe["asset_status"] == "In Service", customer["nomor_sambungan"]
