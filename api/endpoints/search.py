"""The header search box (ui.md § Search, US-23): `network.search()` for every role.

A pasted `lat, lon` never reaches the api: the browser handles it (architecture.md § API).
"""

from typing import Annotated, Any, Literal

from django.db import connection
from django.http import HttpRequest
from ninja import Field, Query, Router, Schema

from accounts.auth import Roles
from accounts.roles import ALL_ROLES

router = Router(tags=["search"])

# The Search results dock tab shows at most this many rows (ui.md § Search).
MAX_RESULTS = 500


class SearchFilters(Schema):
    q: str
    limit: Annotated[int, Field(ge=1, le=MAX_RESULTS)] = 10


class SearchResult(Schema):
    """One match: the feature, the search key it matched on, and its bbox to zoom to."""

    layer: Literal["customers", "pipes", "nodes", "zones"]
    id: int
    code: str
    label: str | None
    matched: str
    matched_value: str
    bbox: list[float] = Field(description="[west, south, east, north] in EPSG:4326")


@router.get("", auth=Roles(*ALL_ROLES), response=list[SearchResult], operation_id="search")
def search(request: HttpRequest, filters: Query[SearchFilters]) -> list[dict[str, Any]]:
    """Customers, Pipes, Nodes and Zones matching `q`, best first (`network.search()`).

    `limit` is 10 for the dropdown by default, at most 500 (the Search results tab).
    Roles: all.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT layer, id, code, label, matched, matched_value, bbox"
            " FROM network.search(%s, %s)",
            [filters.q, filters.limit],
        )
        columns = [column.name for column in cursor.description or []]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
