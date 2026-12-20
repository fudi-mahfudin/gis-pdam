"""[ops] The nightly run purges export_log rows older than 2 years (prd.md § Retention, S18)."""

from collections.abc import Iterator

import pytest

from .conftest import Stack

AGES = {"ops-retention-old": "2 years 1 day", "ops-retention-recent": "1 year 364 days"}


@pytest.fixture
def aged_rows(stack: Stack) -> Iterator[None]:
    values = ", ".join(
        f"('{actor}', now() - interval '{age}', 'header', '{{zones}}', 'gpkg',"
        ' \'{"scope": "whole"}\', \'{"zones": 2}\')'
        for actor, age in AGES.items()
    )
    stack.sql(
        "INSERT INTO network.export_log (actor, at, kind, layers, format, scope, row_counts)"
        f" VALUES {values}"
    )
    yield
    stack.sql("DELETE FROM network.export_log WHERE actor LIKE 'ops-retention-%'")


@pytest.mark.usefixtures("aged_rows")
def test_a_backup_purges_export_log_rows_older_than_two_years(stack: Stack) -> None:
    result = stack.just("backup")

    assert result.returncode == 0, result.stderr
    left = stack.sql(
        "SELECT actor FROM network.export_log WHERE actor LIKE 'ops-retention-%' ORDER BY actor"
    )
    assert left.splitlines() == ["ops-retention-recent"]
