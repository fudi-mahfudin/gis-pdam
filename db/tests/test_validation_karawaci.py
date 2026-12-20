"""On Karawaci, network.validation_report() finds the generator's deliberate findings: the
`manifest` table of the GeoPackage (dummy-data.md § Asset Status mix and deliberate findings).

The generator proves the data holds exactly those findings, so the report holds no others.
"""

import os
import sqlite3
import time
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).parent.parent.parent

Finding = tuple[str, str, str]


@pytest.fixture(scope="module")
def manifest() -> set[Finding]:
    """(check_code, layer, feature) per manifest row of the loaded GeoPackage."""
    path = Path(os.environ.get("PDAM_KARAWACI_GPKG", REPO / "generator/out/karawaci.gpkg"))
    if not path.is_absolute():
        path = REPO / path
    if not path.is_file():
        pytest.skip(f"no {path}: run `just fetch-data`")
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as gpkg:
        rows = gpkg.execute("SELECT check_code, layer, feature FROM manifest").fetchall()
    return {(str(c), str(layer), str(f)) for c, layer, f in rows}


@pytest.fixture(scope="module")
def report(karawaci: psycopg.Connection) -> set[Finding]:
    rows = karawaci.execute(
        "SELECT check_code, feature->>'layer', feature->>'code' FROM network.validation_report()"
    ).fetchall()
    return {(str(c), str(layer), str(code)) for c, layer, code in rows}


def test_every_manifest_entry_is_found_with_its_check_code(
    manifest: set[Finding], report: set[Finding]
) -> None:
    assert len(manifest) == 13
    assert manifest - report == set()


def test_the_report_holds_no_finding_beyond_the_manifest(
    manifest: set[Finding], report: set[Finding]
) -> None:
    assert report - manifest == set()


def test_the_report_runs_well_within_its_10_s_target(karawaci: psycopg.Connection) -> None:
    started = time.monotonic()
    karawaci.execute("SELECT count(*) FROM network.validation_report()")
    assert time.monotonic() - started < 5
