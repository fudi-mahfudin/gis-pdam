"""The dock tables as XLSX sheets (ui.md § Layout: every tabular tab has Export XLSX).

Each table is recomputed from its `db/` function with the request that produced the tab, so
the file holds what the database says, not what the browser sends.
"""

import json
from collections.abc import Callable, Sequence
from typing import Any, Literal

from django.utils import timezone
from ninja import Field, Schema

from endpoints.analysis import TracedFeature
from endpoints.export_files import Sheet
from endpoints.reports import REPORTS, ReportName
from network import calls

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
    result = calls.isolate(body.pipe_id, body.failed_valve_ids)
    customers = customers_sheet("Affected Customers", result["customers"])
    pipes = pipes_sheet(
        [("isolated", p) for p in result["isolated_pipes"]]
        + [("unsupplied", p) for p in result["unsupplied_pipes"]]
    )
    if body.table == "isolation_customers":
        return [customers]
    if body.table == "isolation_pipes":
        return [pipes]
    start = calls.query_json("SELECT network.pipe_ref(%s)::text", [body.pipe_id])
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


def report_sheets(body: ReportTable, actor: str) -> list[Sheet]:
    report = calls.query_json(
        f"SELECT {REPORTS[body.name]}(%s, %s::jsonb, %s)::text",
        [body.group_by, json.dumps(body.filters), body.zone_id],
    )
    columns: list[str] = report["columns"]
    rows = [[row.get(c) for c in columns] for row in report["rows"]]
    total = ["Total", *(report["total"].get(c) for c in columns[1:])]
    applied = "; ".join(f"{layer} {json.dumps(spec)}" for layer, spec in report["filters"].items())
    footer = [[], [f"Filters applied: {applied or 'none'}"]]
    return [Sheet(body.name, columns, [*rows, total, *footer], count=len(rows))]


def trace_sheets(body: TraceTable, actor: str) -> list[Sheet]:
    result = calls.trace(body.feature.layer, body.feature.id, body.direction)
    return [pipes_sheet([(body.direction, p) for p in result["pipes"]])]


def search_sheets(body: SearchTable, actor: str) -> list[Sheet]:
    found = calls.query_json("SELECT network.search_rows(%s, 500)::text", [body.q])
    columns = ("layer", "code", "label", "matched", "matched_value")
    return [Sheet("Search results", columns, picked(found, columns))]


def validation_sheets(body: ValidationTable, actor: str) -> list[Sheet]:
    findings = calls.query_json("SELECT network.validation_rows()::text")
    columns = ("check_code", "severity", "layer", "code", "message")
    return [Sheet("Validation", columns, picked(findings, columns))]


def pipe_customers_sheets(body: PipeCustomersTable, actor: str) -> list[Sheet]:
    return [customers_sheet("Show Customers", calls.pipe_customers(body.pipe_id))]


def moved_customers_sheets(body: MovedCustomersTable, actor: str) -> list[Sheet]:
    moved = calls.query_json(
        "SELECT network.moved_customer_rows(%s::bigint[])::text", [body.customer_ids]
    )
    rows = [{**c, "from_pipe": body.from_pipe} for c in moved]
    columns = (*CUSTOMER_COLUMNS[:5], "from_pipe", "pipe", "distance_m", "lon", "lat")
    return [Sheet("Moved Customers", columns, picked(rows, columns))]


# Each dock table's sheets, by the request type that names it. The values take their own
# request type; the map's type only promises a request and the actor.
SHEETS: dict[type[Schema], Callable[[Any, str], list[Sheet]]] = {
    IsolationTable: isolation_sheets,
    TraceTable: trace_sheets,
    SearchTable: search_sheets,
    ReportTable: report_sheets,
    ValidationTable: validation_sheets,
    PipeCustomersTable: pipe_customers_sheets,
    MovedCustomersTable: moved_customers_sheets,
}


def table_sheets(body: TableRequest, actor: str) -> list[Sheet]:
    """The sheets of a dock table's export, in tab order."""
    return SHEETS[type(body)](body, actor)
