"""Fixtures: the generator run over the hand-made fixture area and, when it has been fetched,
over the pinned Karawaci extract (`just fetch-osm`)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pyproj import Transformer

from pdam_generator.areas import KARAWACI, Area
from pdam_generator.fetch import extract_paths, read_pinned
from pdam_generator.osm import Extract, read_extract
from tests import osm_fixture

GENERATOR = Path(__file__).parent.parent
SEED = 20261220


def fixture_area() -> Area:
    to_lonlat = Transformer.from_crs(32748, 4326, always_xy=True)
    x, y = osm_fixture.SOURCE_XY
    lon, lat = to_lonlat.transform(osm_fixture.ORIGIN[0] + x, osm_fixture.ORIGIN[1] + y)
    return Area(
        name="fixture",
        kecamatan_relation=osm_fixture.KECAMATAN_RELATION,
        source_lonlat=(lon, lat),
        snapshot=KARAWACI.snapshot,
        extract_sha256="",
        context_sha256="",
        customers=osm_fixture.CUSTOMERS,
        dataset_url="",
        dataset_sha256="",
        nomor_prefix="FIX",
    )


def run_fixture(osm_file: Path, out: Path, seed: int, *flags: str) -> Path:
    """Generate in a fresh interpreter, so str-hash randomisation would show up as a diff."""
    subprocess.run(
        [sys.executable, "-m", "tests.run_fixture", str(osm_file), str(out), str(seed), *flags],
        cwd=GENERATOR,
        check=True,
    )
    return out


@pytest.fixture(scope="session")
def fixture_osm(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("osm") / "fixture.json"
    path.write_text(json.dumps(osm_fixture.build()))
    return path


@pytest.fixture(scope="session")
def fixture_gpkg(fixture_osm: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run_fixture(fixture_osm, tmp_path_factory.mktemp("gen") / "fixture.gpkg", SEED)


def run_karawaci(out: Path, seed: int) -> Path:
    cmd = [
        sys.executable,
        "-m",
        "pdam_generator",
        "--area",
        "karawaci",
        "--seed",
        str(seed),
        "--out",
        str(out),
    ]
    subprocess.run(cmd, cwd=GENERATOR, check=True)
    return out


@pytest.fixture(scope="session")
def karawaci_gpkg(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not KARAWACI.context_sha256:
        pytest.skip("the Karawaci context extract is not pinned yet (areas.py)")
    if not all(path.exists() for path in extract_paths(KARAWACI)):
        pytest.skip("pinned Karawaci OSM extract not present: run `just fetch-osm`")
    return run_karawaci(tmp_path_factory.mktemp("gen") / "karawaci.gpkg", SEED)


@pytest.fixture(scope="session", params=["fixture", "karawaci"])
def gpkg(request: pytest.FixtureRequest) -> Path:
    """Each dataset in turn, for the invariants that hold for every area."""
    return Path(request.getfixturevalue(f"{request.param}_gpkg"))


@pytest.fixture(scope="session")
def fixture(fixture_osm: Path, fixture_gpkg: Path) -> tuple[Path, Extract]:
    """The fixture GeoPackage with the OSM input it was generated from."""
    doc = json.loads(fixture_osm.read_text())
    return fixture_gpkg, read_extract(doc, osm_fixture.KECAMATAN_RELATION)


@pytest.fixture(scope="session")
def karawaci(karawaci_gpkg: Path) -> tuple[Path, Extract]:
    return karawaci_gpkg, read_extract(read_pinned(KARAWACI), KARAWACI.kecamatan_relation)


@pytest.fixture(scope="session", params=["fixture", "karawaci"])
def dataset(request: pytest.FixtureRequest) -> tuple[Path, Extract]:
    """Each dataset with its OSM input, for the invariants that hold for every area."""
    result: tuple[Path, Extract] = request.getfixturevalue(request.param)
    return result
