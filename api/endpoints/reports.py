"""The four reports as dock tables (ui.md § Reports), over a whitelisted registry.

Each report is its `db/` function, `network.report_<name>(group_by, filters, zone_id)`; this
module only checks roles and parameters and serialises (CODING_STANDARDS.md § api/ is thin).
"""

import json
from typing import Any, Literal

from django.db import connection, transaction
from django.http import HttpRequest
from ninja import Field, Query, Router, Schema
from ninja.errors import ValidationError

from accounts.auth import Roles
from accounts.roles import ALL_ROLES
from endpoints.rules import Rejection

router = Router(tags=["reports"], auth=Roles(*ALL_ROLES))

type ReportName = Literal["pipe_length", "customer_count", "asset_count", "zone_summary"]

# The registry: report name → its `db/` function. Its group-by fields are whitelisted in `db/`
# (network.report_fields), which rejects any other with INVALID_GROUP_BY.
REPORTS: dict[str, str] = {
    "pipe_length": "network.report_pipe_length",
    "customer_count": "network.report_customer_count",
    "asset_count": "network.report_asset_count",
    "zone_summary": "network.report_zone_summary",
}
PARAMS = frozenset({"group_by", "filters", "zone_id"})

type Cell = bool | int | float | str | None


class ReportOptions(Schema):
    """A report as the Reports dialog offers it."""

    name: ReportName
    group_by: list[str]
    min_group_by: int
    max_group_by: int
    filter_layers: list[str]


class Report(Schema):
    """A report result: `columns` (group-bys, then measures) name the keys of each row."""

    report: ReportName
    columns: list[str]
    rows: list[dict[str, Cell]]
    total: dict[str, Cell]
    filters: dict[str, dict[str, Any]]


class ReportParams(Schema):
    group_by: list[str] = Field(default_factory=list)
    filters: str = "{}"
    zone_id: int | None = None


def _query(sql: str, params: list[Any]) -> Any:
    # A savepoint, so a rejection leaves the request's connection usable.
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()
    # Django hands jsonb back as text.
    return json.loads(row[0]) if row and row[0] is not None else None


def _filters(text: str) -> str:
    try:
        json.loads(text)
    except ValueError:
        raise ValidationError([{"loc": ["query", "filters"], "msg": "not JSON"}]) from None
    return text


@router.get("", response=list[ReportOptions], operation_id="listReports")
def list_reports(request: HttpRequest) -> Any:
    """The reports with the group-by fields each offers, from `network.report_options()`.

    Roles: all.
    """
    return _query("SELECT network.report_options()::text", []) or []


@router.get("/{name}", response={200: Report, 422: Rejection}, operation_id="runReport")
def run_report(request: HttpRequest, name: ReportName, params: Query[ReportParams]) -> Any:
    """Run one report: `group_by` (repeated), `filters` ({layer: filter spec} as JSON, the
    user's active filters) and `zone_id` (absent: the whole network). Unknown reports or
    parameters are 422, as are INVALID_GROUP_BY and INVALID_FILTER. Roles: all.
    """
    unknown = sorted(set(request.GET) - PARAMS)
    if unknown:
        raise ValidationError(
            [{"loc": ["query", key], "msg": "unknown parameter"} for key in unknown]
        )
    return _query(
        f"SELECT {REPORTS[name]}(%s, %s::jsonb, %s)::text",
        [params.group_by, _filters(params.filters), params.zone_id],
    )
