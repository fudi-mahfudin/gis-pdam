"""What every export shares: its time budget, its rejection, and its `export_log` row.

The feature cap is `db/`'s (EXPORT_TOO_LARGE from network.export_features()); the 120 s budget
is enforced here as a statement timeout and a subprocess timeout, and a miss is answered with
the same rule code (schema.md § Rule codes).
"""

import json
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import psycopg
from django.conf import settings
from django.db import OperationalError, connection
from django.db.backends.utils import CursorWrapper
from django.http import HttpRequest

from endpoints.rules import Rejection

TOO_LARGE = "EXPORT_TOO_LARGE"


class ExportTooLongError(Exception):
    """The export ran past its time budget."""


@dataclass
class Budget:
    """The seconds an export may still take (settings.EXPORT_TIMEOUT_S from its start)."""

    deadline: float = field(default_factory=lambda: time.monotonic() + settings.EXPORT_TIMEOUT_S)

    def left(self) -> float:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise ExportTooLongError
        return left

    def limit(self, cursor: CursorWrapper) -> None:
        """Let the next statements on `cursor` run only as long as the budget lasts."""
        cursor.execute("SELECT set_config('statement_timeout', %s, true)", [f"{self.left():.3f}s"])


@contextmanager
def within_budget() -> Iterator[None]:
    """Turn a statement or ogr2ogr timeout into ExportTooLongError; other errors pass through."""
    try:
        yield
    except OperationalError as error:
        if isinstance(error.__cause__, psycopg.errors.QueryCanceled):
            raise ExportTooLongError from error
        raise
    except subprocess.TimeoutExpired as error:
        raise ExportTooLongError from error


def too_long() -> Rejection:
    """The 422 EXPORT_TOO_LARGE of an export past its time budget."""
    return Rejection(
        rule=TOO_LARGE,
        message=(
            f"The export took longer than {settings.EXPORT_TIMEOUT_S} s:"
            " narrow the filters/extent or use QGIS"
        ),
        feature_ids=[],
    )


@dataclass(frozen=True)
class LogEntry:
    """One `network.export_log` row (schema.md § Audit and logs)."""

    kind: str
    format: str
    scope: dict[str, Any]
    row_counts: dict[str, int]
    layers: list[str] | None = None
    table_name: str | None = None
    filters: dict[str, Any] = field(default_factory=dict)


def log_export(request: HttpRequest, entry: LogEntry) -> None:
    """Record who exported what (US-29). export_log is not a feature table: no audit."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO network.export_log"
            " (actor, kind, layers, table_name, format, scope, filters, row_counts)"
            " VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)",
            [
                request.user.get_username(),
                entry.kind,
                entry.layers,
                entry.table_name,
                entry.format,
                json.dumps(entry.scope),
                json.dumps(entry.filters),
                json.dumps(entry.row_counts),
            ],
        )
