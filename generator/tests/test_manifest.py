"""The deliberate findings (dummy-data.md § Asset Status mix and deliberate findings): 10-20
entries in the `manifest`, at least one per Validation Report check, and the data holds
exactly those findings and no others."""

from pathlib import Path

import pytest

from tests.checks import CHECKS
from tests.conftest import run_fixture
from tests.gpkg_reader import query, read_layer
from tests.manifest import manifest


def test_karawaci_manifest_lists_10_to_20_findings(karawaci_gpkg: Path) -> None:
    assert 10 <= len(read_layer(karawaci_gpkg, "manifest")) <= 20


@pytest.mark.parametrize("check_code", sorted(CHECKS))
def test_the_data_holds_exactly_the_manifest_findings(gpkg: Path, check_code: str) -> None:
    listed = manifest(gpkg, check_code)
    assert listed
    assert CHECKS[check_code](gpkg) == listed


def test_manifest_rows_name_real_features_and_known_checks(gpkg: Path) -> None:
    keys = {"nodes": "asset_code", "pipes": "asset_code", "customers": "nomor_sambungan"}
    for row in read_layer(gpkg, "manifest"):
        assert row["check_code"] in CHECKS
        assert row["note"]
        codes = {f[keys[row["layer"]]] for f in read_layer(gpkg, row["layer"])}
        assert row["feature"] in codes


def test_an_unpublished_area_such_as_the_city_scale_has_no_manifest(
    fixture_osm: Path, tmp_path: Path
) -> None:
    gpkg = run_fixture(fixture_osm, tmp_path / "city.gpkg", 20261220, "unpublished")

    tables = {name for (name,) in query(gpkg, "SELECT table_name FROM gpkg_contents")}
    assert "manifest" not in tables
    assert {"zones", "nodes", "pipes", "customers"} <= tables
