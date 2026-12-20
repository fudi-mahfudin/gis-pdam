"""Export (S16, US-27/28/29): the header Export (POST /api/export) and dock tables as XLSX
(POST /api/export/table). Every export is logged in `export_log`.

The rows come from `db/` (`network.export_features()` over the `*_filtered()` functions, and
each dock table's own function; ADR 0003); this module checks roles and the time budget,
writes the file and logs it.
"""

from typing import Annotated, Any

from django.db import connection, transaction
from django.http import HttpRequest
from ninja import Body, Router
from ninja.errors import HttpError

from accounts.auth import Roles
from accounts.roles import ALL_ROLES, Role, role_of
from endpoints.export_files import FILE_RESPONSE, XLSX, Sheet, attachment, xlsx_file
from endpoints.export_layers import ExportRequest, header_entry, read_layers, write_file
from endpoints.export_tables import ReportTable, TableRequest, ValidationTable, table_sheets
from endpoints.exporting import (
    Budget,
    ExportTooLongError,
    LogEntry,
    log_export,
    too_long,
    within_budget,
)
from endpoints.rules import Rejection

router = Router(tags=["export"], auth=Roles(*ALL_ROLES))


@router.post(
    "",
    response={422: Rejection},
    operation_id="exportLayers",
    openapi_extra=FILE_RESPONSE,
)
def export_layers(request: HttpRequest, body: ExportRequest) -> Any:
    """The header Export: the chosen layers with the active filters, for the whole network or
    the map extent, as one GeoPackage (EPSG:32748) or one XLSX sheet per layer (points with
    lon/lat, Pipes with Length and no geometry). Written to `export_log`.

    422 EXPORT_TOO_LARGE over 250k features in a layer or past 120 s; INVALID_FILTER.
    Roles: all.
    """
    budget = Budget()
    try:
        with within_budget():
            layers = read_layers(body, budget)
            response = write_file(body, layers, budget)
    except ExportTooLongError:
        return 422, too_long()
    log_export(request, header_entry(body, layers))
    return response


def table_entry(body: TableRequest, sheets: list[Sheet]) -> LogEntry:
    counts = {sheet.title: sheet.row_count for sheet in sheets if sheet.title != "Summary"}
    if isinstance(body, ReportTable):
        scope = body.model_dump(include={"name", "group_by", "zone_id"})
        return LogEntry(
            kind="report", format="xlsx", scope=scope, table_name=f"report:{body.name}",
            filters=body.filters, row_counts=counts,
        )  # fmt: skip
    scope = body.model_dump(exclude={"table"})
    return LogEntry(
        kind="table", format="xlsx", scope=scope, table_name=body.table, row_counts=counts
    )


@router.post(
    "/table",
    response={422: Rejection},
    operation_id="exportTable",
    openapi_extra=FILE_RESPONSE,
)
def export_table(
    request: HttpRequest, body: Annotated[TableRequest, Body(discriminator="table")]
) -> Any:
    """A dock table as XLSX: `table` names the tab and the other fields are the request that
    produced it (Valve Isolation `isolation` gives the four-sheet Export list: Summary, Valves
    to close, Affected Customers, Pipes). The table is recomputed by its `db/` function and
    written to `export_log`. Roles: all; `validation` Editors and Admins (403 for a Viewer).
    """
    if isinstance(body, ValidationTable) and role_of(request.user) == Role.VIEWER:
        raise HttpError(403, "Validation is for Editors and Admins")
    budget = Budget()
    try:
        with within_budget(), transaction.atomic(), connection.cursor() as cursor:
            budget.limit(cursor)
            sheets = table_sheets(body, request.user.get_username())
        response = attachment(xlsx_file(sheets), "xlsx", XLSX)
    except ExportTooLongError:
        return 422, too_long()
    log_export(request, table_entry(body, sheets))
    return response
