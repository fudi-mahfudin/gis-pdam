"""[ops] `just load-data [--replace] <file>`: the Load from a GeoPackage (slices.md § S5a).

The fixture GeoPackage comes from the generator's fixture area. The Karawaci case runs when a
Karawaci GeoPackage is present (`just fetch-data`, or PDAM_KARAWACI_GPKG) and skips otherwise.
The stack is left as the seed made it (the two fixture Zones) for the tests that follow.
"""

import os
import sqlite3
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from .conftest import ROOT, Stack

LAYERS = ("golongan_tarif", "zones", "nodes", "pipes", "customers")
FIVE_MINUTES = 300
CLEAR = (
    "TRUNCATE network.customers, network.pipes, network.nodes, network.zones,"
    " network.audit_log, network.audit_tx"
)
VERSIONS = """
SELECT string_agg(DISTINCT version::text, ',') FROM (
    SELECT version FROM network.zones UNION ALL SELECT version FROM network.nodes
    UNION ALL SELECT version FROM network.pipes UNION ALL SELECT version FROM network.customers
) AS v
"""
ANALYZED = f"""
SELECT count(*) FROM pg_stat_user_tables
WHERE schemaname = 'network' AND relname IN ({", ".join(f"'{t}'" for t in LAYERS)})
    AND last_analyze > now() - interval '10 minutes'
    AND last_vacuum > now() - interval '10 minutes'
"""
GENERATE_FIXTURE = """
import json, sys
from pathlib import Path
from tests import osm_fixture
osm = Path(sys.argv[1]) / "fixture.json"
osm.write_text(json.dumps(osm_fixture.build()))
"""


@pytest.fixture(scope="module")
def fixture_gpkg(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("load")
    generator = ROOT / "generator"
    uv = ["uv", "run", "--frozen", "python"]
    subprocess.run([*uv, "-c", GENERATE_FIXTURE, str(out)], cwd=generator, check=True)
    subprocess.run(
        [*uv, "-m", "tests.run_fixture", str(out / "fixture.json"), str(out / "fixture.gpkg"), "1"],
        cwd=generator,
        check=True,
    )
    return out / "fixture.gpkg"


def karawaci_gpkg() -> Path:
    path = Path(os.environ.get("PDAM_KARAWACI_GPKG", ROOT / "generator/out/karawaci.gpkg"))
    if not path.is_file():
        pytest.skip(f"{path} not present: run `just fetch-data` (or set PDAM_KARAWACI_GPKG)")
    return path


def gpkg_counts(path: Path) -> dict[str, int]:
    with sqlite3.connect(path) as conn:
        return {
            layer: conn.execute(f"SELECT count(*) FROM {layer}").fetchone()[0] for layer in LAYERS
        }


def printed_counts(stdout: str) -> dict[str, int]:
    words = (line.split() for line in stdout.splitlines())
    return {w[0]: int(w[1]) for w in words if len(w) == 2 and w[0] in LAYERS}


def manifest_counts(path: Path) -> dict[str, int]:
    """The deliberate findings of a generated GeoPackage per check code (its `manifest`)."""
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT check_code, count(*) FROM manifest GROUP BY check_code")
        return {str(code): int(n) for code, n in rows}


def printed_findings(stdout: str) -> dict[str, int]:
    """The finding counts per check code that the post-load summary prints (S12)."""
    _, _, findings = stdout.partition("Validation Report findings")
    words = (line.split() for line in findings.splitlines()[1:])
    return {w[0]: int(w[1]) for w in words if len(w) == 2 and w[0].isupper()}


def db_counts(stack: Stack) -> dict[str, int]:
    return {layer: int(stack.sql(f"SELECT count(*) FROM network.{layer}")) for layer in LAYERS}


def backups(stack: Stack) -> set[Path]:
    return set(stack.backup_dir.glob("pdam-*.dump"))


@pytest.fixture(autouse=True, scope="module")
def leave_the_seeded_stack(stack: Stack) -> Iterator[None]:
    yield
    stack.sql(CLEAR)
    stack.sql((ROOT / "db/fixtures/zones.sql").read_text())


@pytest.fixture
def seeded(stack: Stack) -> None:
    """The network holds the two fixture Zones, as `just dev-seed` leaves it."""
    stack.sql(CLEAR)
    stack.sql((ROOT / "db/fixtures/zones.sql").read_text())


@pytest.fixture
def empty(stack: Stack) -> None:
    stack.sql(CLEAR)


@pytest.mark.parametrize("dataset", ["fixture", "karawaci"])
def test_a_load_into_an_empty_network_commits_in_5_min_with_counts_matching_the_file(
    stack: Stack, empty: None, dataset: str, request: pytest.FixtureRequest
) -> None:
    path = request.getfixturevalue("fixture_gpkg") if dataset == "fixture" else karawaci_gpkg()

    started = time.monotonic()
    result = stack.just("load-data", str(path))
    elapsed = time.monotonic() - started

    assert result.returncode == 0, result.stderr
    assert elapsed <= FIVE_MINUTES, f"{path.name}: loaded in {elapsed:.0f} s"
    assert printed_counts(result.stdout) == gpkg_counts(path) == db_counts(stack)
    assert printed_findings(result.stdout) == manifest_counts(path)
    assert stack.sql("SELECT operation FROM network.audit_tx") == "load"
    assert stack.sql(VERSIONS) == "1"
    # S17: vacuumed and analysed at once (statistics, and the GIN pending lists merged).
    assert stack.sql(ANALYZED) == str(len(LAYERS))


def test_a_load_into_a_network_with_data_is_refused(
    stack: Stack, seeded: None, fixture_gpkg: Path
) -> None:
    result = stack.just("load-data", str(fixture_gpkg))

    assert result.returncode != 0
    assert "NETWORK_NOT_EMPTY" in result.stderr
    assert (
        stack.sql("SELECT string_agg(code, ',' ORDER BY code) FROM network.zones") == "ZN-01,ZN-02"
    )


def test_replace_without_confirmation_changes_nothing(
    stack: Stack, seeded: None, fixture_gpkg: Path
) -> None:
    before = backups(stack)

    result = stack.just("load-data", "--replace", str(fixture_gpkg), stdin="no\n")

    assert result.returncode != 0
    assert "Not confirmed" in result.stderr
    assert backups(stack) == before
    assert stack.sql("SELECT count(*) FROM network.zones") == "2"


def test_replace_asks_for_confirmation_backs_up_and_replaces(
    stack: Stack, seeded: None, fixture_gpkg: Path
) -> None:
    before = backups(stack)

    result = stack.just("load-data", "--replace", str(fixture_gpkg), stdin="replace\n")

    assert result.returncode == 0, result.stderr
    assert "Type 'replace' to confirm" in result.stdout + result.stderr
    assert len(backups(stack) - before) == 1
    assert db_counts(stack) == gpkg_counts(fixture_gpkg)
    assert stack.sql("SELECT operation FROM network.audit_tx") == "load"
