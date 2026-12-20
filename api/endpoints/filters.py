"""The filter fields per layer, for the Filter sections of Layers & legend (ui.md § Filters)."""

import json
from typing import Any, Literal

from django.db import connection
from django.http import HttpRequest
from ninja import Router, Schema

from accounts.auth import Roles
from accounts.roles import ALL_ROLES

router = Router(tags=["filters"])

type OptionValue = bool | int | str


class FilterOption(Schema):
    """One option: `value` as a filter spec holds it, `code` as the tile property carries it."""

    value: OptionValue
    code: OptionValue


class FilterField(Schema):
    """A filter field: a list of values (OR) or an inclusive {min, max} range."""

    field: str
    kind: Literal["values", "range"]
    property: str
    options: list[FilterOption]


@router.get("", auth=Roles(*ALL_ROLES), response={200: dict[str, list[FilterField]]})
def filter_fields(request: HttpRequest) -> Any:
    """The filter fields of every filter layer, from `network.filter_options()`.

    Keys are the filter layers (pipes, valves, junctions, hydrants, bulk_meters, pumps,
    reservoirs, sources, customers), each with its fields in display order. Roles: all.
    """
    with connection.cursor() as cursor:
        # Django hands jsonb back as text.
        cursor.execute("SELECT network.filter_options()::text")
        row = cursor.fetchone()
    return json.loads(row[0]) if row else {}
