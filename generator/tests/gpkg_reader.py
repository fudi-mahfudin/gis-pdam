"""Reads the generator's GeoPackage back the way a client (ogr2ogr, QGIS) sees it."""

import sqlite3
import struct
from pathlib import Path
from typing import Any

import shapely

_ENVELOPE_BYTES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def decode(blob: bytes) -> Any:
    """A GeoPackage geometry blob (header + WKB) as a shapely geometry."""
    magic, _version, flags = struct.unpack_from("<2sBB", blob)
    assert magic == b"GP"
    offset = 8 + _ENVELOPE_BYTES[(flags >> 1) & 0b111]
    return shapely.from_wkb(blob[offset:])


def read_layer(path: Path, layer: str) -> list[dict[str, Any]]:
    """Every row of a layer as a dict; a `geom` column comes back as shapely geometry."""
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(f'SELECT * FROM "{layer}" ORDER BY fid')]
    for row in rows:
        if row.get("geom") is not None:
            row["geom"] = decode(row["geom"])
    return rows


def query(path: Path, sql: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(path) as conn:
        return list(conn.execute(sql))
