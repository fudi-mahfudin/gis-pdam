"""[ops] Backup → restore into a scratch DB gives the same data (US-31, slices.md § S18)."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from .conftest import Stack

SCRATCH = "pdam_restore_drill"

# Rows per table in every non-system schema (network, Django's tables, dbmate's).
ROW_COUNTS = """
SELECT format('%I.%I', schemaname, relname),
       (xpath('/row/n/text()',
              query_to_xml(format('SELECT count(*) AS n FROM %I.%I', schemaname, relname),
                           false, true, '')))[1]::text
FROM pg_stat_user_tables
ORDER BY 1;
"""

FINDING_COUNTS = """
SELECT check_code, severity, count(*)
FROM network.validation_report()
GROUP BY check_code, severity
ORDER BY check_code, severity;
"""


@pytest.fixture(scope="module")
def dump(stack: Stack) -> Path:
    result = stack.just("backup")
    assert result.returncode == 0, result.stderr
    path = stack.backup_dir / result.stdout.strip().splitlines()[-1]
    assert path.is_file()
    return path


@pytest.fixture(scope="module")
def restored(stack: Stack, dump: Path) -> Iterator[str]:
    result = stack.just("restore", str(dump), SCRATCH)
    assert result.returncode == 0, result.stderr
    yield SCRATCH
    stack.sql(f"DROP DATABASE IF EXISTS {SCRATCH} WITH (FORCE)")


def test_backup_writes_the_dump_and_its_roles(dump: Path) -> None:
    assert dump.name.startswith("pdam-")
    assert dump.with_name(dump.name.removesuffix(".dump") + ".roles.sql").is_file()


def test_restored_scratch_db_has_the_same_row_counts(stack: Stack, restored: str) -> None:
    live = stack.sql(ROW_COUNTS)

    assert "network.zones|2" in live.splitlines()
    assert stack.sql(ROW_COUNTS, database=restored) == live


def test_restored_scratch_db_has_the_same_validation_findings(
    stack: Stack, restored: str, request: pytest.FixtureRequest
) -> None:
    if not stack.exists("to_regprocedure('network.validation_report()')"):
        request.applymarker(
            pytest.mark.xfail(strict=True, reason="network.validation_report() arrives in S12")
        )

    assert stack.sql(FINDING_COUNTS, database=restored) == stack.sql(FINDING_COUNTS)


def test_restore_refuses_a_database_that_is_not_empty(stack: Stack, dump: Path) -> None:
    result = stack.just("restore", str(dump))

    assert result.returncode != 0
    assert "is not empty" in result.stderr
