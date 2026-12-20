"""A minimal, byte-deterministic GeoPackage 1.4 writer (no GDAL needed).

GDAL stamps the wall clock into gpkg_contents; writing the file ourselves keeps every byte a
function of the input (CODING_STANDARDS.md § generator/ is deterministic and offline).
"""

import sqlite3
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import shapely

SRS_ID = 32748
_SRS_DEFINITION = (
    'PROJCS["WGS 84 / UTM zone 48S",GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",'
    '6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
    'PARAMETER["central_meridian",105],PARAMETER["scale_factor",0.9996],'
    'PARAMETER["false_easting",500000],PARAMETER["false_northing",10000000],'
    'UNIT["metre",1],AUTHORITY["EPSG","32748"]]'
)
_WGS84 = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]'
)
_SRS_ROWS = [
    ("WGS 84 geodetic", 4326, "EPSG", 4326, _WGS84),
    ("Undefined cartesian SRS", -1, "NONE", -1, "undefined"),
    ("Undefined geographic SRS", 0, "NONE", 0, "undefined"),
    ("WGS 84 / UTM zone 48S", SRS_ID, "EPSG", SRS_ID, _SRS_DEFINITION),
]


@dataclass(frozen=True)
class Layer:
    """One table. `geometry_type` is None for an attribute table (no `geom` column)."""

    name: str
    geometry_type: str | None
    columns: Sequence[tuple[str, str]]  # (name, GeoPackage SQL type), excluding fid and geom
    rows: Sequence[Sequence[Any]]  # values in column order, then the geometry if any
    description: str


def encode(geometry: Any) -> bytes:
    """A shapely geometry as a GeoPackage blob: little-endian header with an XY envelope."""
    min_x, min_y, max_x, max_y = geometry.bounds
    header = struct.pack("<2sBBi4d", b"GP", 0, 0b0000_0011, SRS_ID, min_x, max_x, min_y, max_y)
    wkb: bytes = shapely.to_wkb(geometry, byte_order=1, output_dimension=2)
    return header + wkb


def _create_metadata(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE gpkg_spatial_ref_sys (srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY,
          organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
          definition TEXT NOT NULL, description TEXT);
        CREATE TABLE gpkg_contents (table_name TEXT NOT NULL PRIMARY KEY,
          data_type TEXT NOT NULL, identifier TEXT UNIQUE, description TEXT DEFAULT '',
          last_change DATETIME NOT NULL, min_x DOUBLE, min_y DOUBLE, max_x DOUBLE,
          max_y DOUBLE, srs_id INTEGER REFERENCES gpkg_spatial_ref_sys(srs_id));
        CREATE TABLE gpkg_geometry_columns (table_name TEXT NOT NULL, column_name TEXT NOT NULL,
          geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL, z TINYINT NOT NULL,
          m TINYINT NOT NULL, CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name));
        """
    )
    conn.executemany("INSERT INTO gpkg_spatial_ref_sys VALUES (?, ?, ?, ?, ?, NULL)", _SRS_ROWS)


def _write_layer(conn: sqlite3.Connection, layer: Layer, timestamp: str) -> None:
    columns = ", ".join(f'"{name}" {sql_type}' for name, sql_type in layer.columns)
    geom = f', "geom" {layer.geometry_type}' if layer.geometry_type else ""
    conn.execute(f'CREATE TABLE "{layer.name}" (fid INTEGER PRIMARY KEY, {columns}{geom})')
    width = len(layer.columns) + (1 if layer.geometry_type else 0)
    marks = ", ".join("?" * width)
    names = ", ".join(f'"{name}"' for name, _ in layer.columns) + (', "geom"' if geom else "")
    rows = [[*r[:-1], encode(r[-1])] if geom else list(r) for r in layer.rows]
    conn.executemany(f'INSERT INTO "{layer.name}" ({names}) VALUES ({marks})', rows)
    if layer.geometry_type is None:
        conn.execute(
            "INSERT INTO gpkg_contents (table_name, data_type, identifier, description,"
            " last_change) VALUES (?, 'attributes', ?, ?, ?)",
            (layer.name, layer.name, layer.description, timestamp),
        )
        return
    bounds = shapely.total_bounds([r[-1] for r in layer.rows]).tolist()
    conn.execute(
        "INSERT INTO gpkg_contents VALUES (?, 'features', ?, ?, ?, ?, ?, ?, ?, ?)",
        (layer.name, layer.name, layer.description, timestamp, *bounds, SRS_ID),
    )
    conn.execute(
        "INSERT INTO gpkg_geometry_columns VALUES (?, 'geom', ?, ?, 0, 0)",
        (layer.name, layer.geometry_type, SRS_ID),
    )


def write(path: Path, layers: Sequence[Layer], snapshot: str) -> None:
    """Write `layers` to a new GeoPackage at `path`; gpkg_contents is stamped `snapshot`."""
    timestamp = snapshot.replace("Z", ".000Z")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    conn = sqlite3.connect(partial)
    try:
        conn.execute("PRAGMA application_id = 1196444487")  # 'GPKG'
        conn.execute("PRAGMA user_version = 10400")
        _create_metadata(conn)
        for layer in layers:
            _write_layer(conn, layer, timestamp)
        conn.commit()
        conn.execute("VACUUM")
    finally:
        conn.close()
    partial.replace(path)
