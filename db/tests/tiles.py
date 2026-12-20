"""Helpers for the tile tests: tile numbers for a lon/lat and decoded tile features."""

import math
from typing import Any

import mapbox_vector_tile
import psycopg
from psycopg import sql

LAYERS = ("zones", "pipes", "nodes", "customers")


def tile_at(lon: float, lat: float, z: int) -> tuple[int, int]:
    """The x/y of the Web Mercator tile holding lon/lat at zoom z."""
    n = 2**z
    x = math.floor((lon + 180) / 360 * n)
    lat_r = math.radians(lat)
    y = math.floor((1 - math.asinh(math.tan(lat_r)) / math.pi) / 2 * n)
    return x, y


def tiles_over(bbox: tuple[float, float, float, float], z: int) -> list[tuple[int, int, int]]:
    """Every z/x/y tile covering the lon/lat bbox (west, south, east, north)."""
    west, south, east, north = bbox
    x0, y0 = tile_at(west, north, z)
    x1, y1 = tile_at(east, south, z)
    return [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def tile(db: psycopg.Connection, layer: str, z: int, x: int, y: int) -> bytes:
    query = sql.SQL("SELECT network.{}(%s, %s, %s)").format(sql.Identifier(f"tile_{layer}"))
    row = db.execute(query, (z, x, y)).fetchone()
    assert row is not None
    return bytes(row[0])


def features(
    db: psycopg.Connection, layer: str, bbox: tuple[float, float, float, float], z: int
) -> list[dict[str, Any]]:
    """The features of `layer` in every tile over `bbox` at zoom z (one per tile it crosses)."""
    found: list[dict[str, Any]] = []
    for z_, x, y in tiles_over(bbox, z):
        decoded = mapbox_vector_tile.decode(tile(db, layer, z_, x, y))
        found.extend(decoded.get(layer, {}).get("features", []))
    return found
