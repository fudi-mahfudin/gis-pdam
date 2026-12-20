"""The dock tables as XLSX sheets (ui.md § Layout: every tabular tab has Export XLSX).

Each table is recomputed from its `db/` function with the request that produced the tab, so
the file holds what the database says, not what the browser sends.
"""

import json
from collections.abc import Sequence
from typing import Any, Literal

from django.db import connection, transaction
from django.utils import timezone
from ninja import Field, Schema

from endpoints.analysis import TracedFeature
from endpoints.export_files import Sheet
from endpoints.reports import REPORTS, ReportName

CUSTOMER_COLUMNS = (
    "nomor_sambungan", "name", "address", "golongan_tarif", "customer_status", "pipe", "lon", "lat",
)  # fmt: skip
PIPE_COLUMNS = (
    "asset_code", "effect", "pipe_class", "distribution_order", "nominal_diameter_mm",
    "material", "customer_count",
)  # fmt: skip
VALVE_COLUMNS = ("asset_code", "valve_kind", "diameter_mm", "lon", "lat")


class IsolationTable(Schema):
    """Summary & Valves' Export list (all four sheets), or the Affected Customers or Pipes tab."""

    table: Literal["isolation", "isolation_customers", "isolation_pipes"]
    pipe_id: int
    failed_valve_ids: list[int]


class TraceTable(Schema):
    table: Literal["trace"]
    feature: TracedFeature
    direction: Literal["upstream", "downstream"]


class SearchTable(Schema):
    table: Literal["search"]
    q: str


class ReportTable(Schema):
    """A *Report: <name>* tab: the report's parameters, as for GET /api/reports/{name}."""

    table: Literal["report"]
    name: ReportName
    group_by: list[str] = Field(default_factory=list)
    filters: dict[str, Any] = Field(default_factory=dict)
    zone_id: int | None = None


class ValidationTable(Schema):
    """The Validation (n) tab (Editors and Admins only, like Validate)."""

    table: Literal["validation"]


class PipeCustomersTable(Schema):
    """Show Customers (n): every Customer on the Pipe."""

    table: Literal["pipe_customers"]
    pipe_id: int


class MovedCustomersTable(Schema):
    """Moved Customers (n): the Customers a fix moved off `from_pipe` (its Asset Code; the
    Pipe may be gone since)."""

    table: Literal["moved_customers"]
    from_pipe: str
    customer_ids: list[int]


type TableRequest = (
    IsolationTable | TraceTable | SearchTable | ReportTable | ValidationTable
    | PipeCustomersTable | MovedCustomersTable
)  # fmt: skip


def query(sql: str, params: Sequence[Any]) -> Any:
    """One jsonb value of a `db/` function (Django hands jsonb back as text)."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()
    return json.loads(row[0]) if row and row[0] is not None else None


def picked(rows: list[dict[str, Any]], columns: Sequence[str]) -> list[list[Any]]:
    """`columns` of each row; `pipe` (a {id, asset_code} reference) as its Asset Code."""
    return [
        [row["pipe"]["asset_code"] if c == "pipe" else row.get(c) for c in columns] for row in rows
    ]


def customers_sheet(title: str, customers: list[dict[str, Any]]) -> Sheet:
    return Sheet(title, CUSTOMER_COLUMNS, picked(customers, CUSTOMER_COLUMNS))


def pipes_sheet(pipes: list[tuple[str, dict[str, Any]]]) -> Sheet:
    rows = [{**pipe, "effect": effect} for effect, pipe in pipes]
    return Sheet("Pipes", PIPE_COLUMNS, picked(rows, PIPE_COLUMNS))


def isolation_sheets(body: IsolationTable, actor: str) -> list[Sheet]:
    result = query("SELECT network.isolate(%s, %s)::text", [body.pipe_id, body.failed_valve_ids])
    customers = customers_sheet("Affected Customers", result["customers"])
    pipes = pipes_sheet(
        [("isolated", p) for p in result["isolated_pipes"]]
        + [("unsupplied", p) for p in result["unsupplied_pipes"]]
    )
    if body.table == "isolation_customers":
        return [customers]
    if body.table == "isolation_pipes":
        return [pipes]
    start = query("SELECT network.pipe_ref(%s)::text", [body.pipe_id])
    facts = [
        ("time", timezone.localtime().isoformat(timespec="seconds")),
        ("actor", actor),
        ("starting_pipe", start["asset_code"] if start else None),
        ("failed_valves", ",".join(v["asset_code"] for v in result["failed_valves"])),
        ("valves_to_close", len(result["valves"])),
        ("pipes_isolated", len(result["isolated_pipes"])),
        ("pipes_losing_supply", len(result["unsupplied_pipes"])),
        ("customers_affected", len(result["customers"])),
    ]
    valves = Sheet("Valves to close", VALVE_COLUMNS, picked(result["valves"], VALVE_COLUMNS))
    return [Sheet("Summary", ("item", "value"), facts), valves, customers, pipes]


def report_sheets(body: ReportTable) -> list[Sheet]:
    report = query(
        f"SELECT {REPORTS[body.name]}(%s, %s::jsonb, %s)::text",
        [body.group_by, json.dumps(body.filters), body.zone_id],
    )
    columns: list[str] = report["columns"]
    rows = [[row.get(c) for c in columns] for row in report["rows"]]
    total = ["Total", *(report["total"].get(c) for c in columns[1:])]
    applied = "; ".join(f"{layer} {json.dumps(spec)}" for layer, spec in report["filters"].items())
    footer = [[], [f"Filters applied: {applied or 'none'}"]]
    return [Sheet(body.name, columns, [*rows, total, *footer], count=len(rows))]


def other_sheets(body: TableRequest) -> list[Sheet]:
    if isinstance(body, TraceTable):
        result = query(
            "SELECT network.trace(%s, %s, %s)::text",
            [body.feature.layer, body.feature.id, body.direction],
        )
        return [pipes_sheet([(body.direction, p) for p in result["pipes"]])]
    if isinstance(body, SearchTable):
        found = query(
            "SELECT coalesce(jsonb_agg(to_jsonb(s)), '[]')::text FROM network.search(%s, 500) AS s",
            [body.q],
        )
        columns: tuple[str, ...] = ("layer", "code", "label", "matched", "matched_value")
        return [Sheet("Search results", columns, picked(found, columns))]
    if isinstance(body, ValidationTable):
        findings = query(
            "SELECT coalesce(jsonb_agg(jsonb_build_object('check_code', v.check_code,"
            " 'severity', v.severity, 'layer', v.feature ->> 'layer', 'code', v.feature ->> 'code',"
            " 'message', v.message)), '[]')::text FROM network.validation_report() AS v",
            [],
        )
        columns = ("check_code", "severity", "layer", "code", "message")
        return [Sheet("Validation", columns, picked(findings, columns))]
    if isinstance(body, PipeCustomersTable):
        rows = query("SELECT network.pipe_customers(%s)::text", [body.pipe_id])
        return [customers_sheet("Show Customers", rows)]
    assert isinstance(body, MovedCustomersTable)
    moved = query("SELECT network.moved_customer_rows(%s::bigint[])::text", [body.customer_ids])
    rows = [{**c, "from_pipe": body.from_pipe} for c in moved]
    columns = (*CUSTOMER_COLUMNS[:5], "from_pipe", "pipe", "distance_m", "lon", "lat")
    return [Sheet("Moved Customers", columns, picked(rows, columns))]


def table_sheets(body: TableRequest, actor: str) -> list[Sheet]:
    """The sheets of a dock table's export, in tab order."""
    if isinstance(body, IsolationTable):
        return isolation_sheets(body, actor)
    if isinstance(body, ReportTable):
        return report_sheets(body)
    return other_sheets(body)
