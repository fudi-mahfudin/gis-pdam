"""Acceptance: the same seed and the same snapshot produce a byte-identical GeoPackage."""

import hashlib
from pathlib import Path

from tests.conftest import SEED, run_fixture, run_karawaci


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_same_seed_and_snapshot_give_a_byte_identical_geopackage(
    fixture_osm: Path, fixture_gpkg: Path, tmp_path: Path
) -> None:
    again = run_fixture(fixture_osm, tmp_path / "again.gpkg", SEED)
    assert sha256(again) == sha256(fixture_gpkg)


def test_another_seed_gives_another_geopackage(
    fixture_osm: Path, fixture_gpkg: Path, tmp_path: Path
) -> None:
    other = run_fixture(fixture_osm, tmp_path / "other.gpkg", SEED + 1)
    assert sha256(other) != sha256(fixture_gpkg)


def test_karawaci_is_byte_identical_for_the_same_seed(karawaci_gpkg: Path, tmp_path: Path) -> None:
    again = run_karawaci(tmp_path / "again.gpkg", SEED)
    assert sha256(again) == sha256(karawaci_gpkg)
