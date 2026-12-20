"""How api/ reads a `db/` function's jsonb result, and the `db/` calls more than one endpoint
makes (an endpoint and its dock table's XLSX), so each is written once."""

import json
from collections.abc import Sequence
from typing import Any

from django.db import connection, transaction
from django.db.backends.utils import CursorWrapper

# Lon/lat from the browser to the stored EPSG:32748 (CODING_STANDARDS.md § Geometry).
POINT_UTM = "ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 32748)"
GEOJSON_UTM = "ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 32748)"


def fetch_json(cursor: CursorWrapper, sql: str, params: Sequence[Any] = ()) -> Any:
    """Run `sql` on `cursor` and parse the one jsonb value it returns (None for no row or
    NULL). Django hands jsonb back as text."""
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return json.loads(row[0]) if row and row[0] is not None else None


def query_json(sql: str, params: Sequence[Any] = ()) -> Any:
    """`fetch_json` on a cursor of its own, in a savepoint: a rejection rolls back only this
    call, never the surrounding transaction."""
    with transaction.atomic(), connection.cursor() as cursor:
        return fetch_json(cursor, sql, params)


def isolate(pipe_id: int, failed_valve_ids: list[int]) -> Any:
    """`network.isolate()`: Valve Isolation of a break on the Pipe."""
    return query_json("SELECT network.isolate(%s, %s)::text", [pipe_id, failed_valve_ids])


def trace(layer: str, feature_id: int, direction: str) -> Any:
    """`network.trace()`: Upstream or Downstream of a Pipe or Node."""
    return query_json("SELECT network.trace(%s, %s, %s)::text", [layer, feature_id, direction])


def pipe_customers(pipe_id: int) -> Any:
    """`network.pipe_customers()`: every Customer on the Pipe (Show Customers)."""
    return query_json("SELECT network.pipe_customers(%s)::text", [pipe_id])
