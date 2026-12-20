"""Zones: one per kelurahan of the kecamatan, ZN-01… by name, never overlapping."""

import itertools
from pathlib import Path

from tests.gpkg_reader import read_layer


def test_one_zone_per_kelurahan_of_the_kecamatan_coded_by_name(fixture_gpkg: Path) -> None:
    zones = read_layer(fixture_gpkg, "zones")
    assert [(z["code"], z["name"], z["supply_zone"]) for z in zones] == [
        ("ZN-01", "East", "Zona 2"),
        ("ZN-02", "Middle", "Zona 2"),
        ("ZN-03", "West", "Zona 2"),
    ]
    assert round(sum(z["geom"].area for z in zones)) == 1200 * 800


def test_karawaci_has_its_16_kelurahan(karawaci_gpkg: Path) -> None:
    zones = read_layer(karawaci_gpkg, "zones")
    assert len(zones) == 16
    assert zones[0]["name"] == "Bojong Jaya"
    assert abs(sum(z["geom"].area for z in zones) / 1e6 - 13.17) < 0.01


def test_zones_do_not_overlap(gpkg: Path) -> None:
    zones = read_layer(gpkg, "zones")
    for a, b in itertools.combinations(zones, 2):
        assert not a["geom"].relate_pattern(b["geom"], "T********"), (a["code"], b["code"])
