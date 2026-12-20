"""Acceptance: Pipe km per Distribution Order roughly matches road km per class (within 10%)."""

from collections import defaultdict
from pathlib import Path

import pytest

from tests import osm_fixture
from tests.gpkg_reader import read_layer

# The OSM profile of Karawaci (dummy-data.md § Why synthetic): trunk 7.6 + primary 14.5,
# secondary 0.6 + tertiary 15.7, residential 111.9, living_street 71.7.
KARAWACI_ROAD_KM = {"Primary": 22.1, "Secondary": 16.3, "Tertiary": 111.9, "Pelayanan": 71.7}


def pipe_km(path: Path) -> dict[str, float]:
    km: dict[str, float] = defaultdict(float)
    for pipe in read_layer(path, "pipes"):
        if pipe["pipe_class"] == "Distribution" and pipe["asset_status"] != "Abandoned":
            km[pipe["distribution_order"]] += pipe["geom"].length / 1000
    return km


@pytest.mark.parametrize("order", sorted(KARAWACI_ROAD_KM))
def test_karawaci_pipe_km_matches_the_osm_profile(karawaci_gpkg: Path, order: str) -> None:
    assert pipe_km(karawaci_gpkg)[order] == pytest.approx(KARAWACI_ROAD_KM[order], rel=0.10)


@pytest.mark.parametrize("order", sorted(osm_fixture.ROAD_KM))
def test_fixture_pipe_km_matches_its_roads(fixture_gpkg: Path, order: str) -> None:
    assert pipe_km(fixture_gpkg)[order] == pytest.approx(osm_fixture.ROAD_KM[order], rel=0.10)
