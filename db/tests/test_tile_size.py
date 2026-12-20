"""[db] No tile in a z12-z16 sample over Karawaci exceeds 500 KB gzip (slices.md § S5b).

Runs on the Karawaci dataset (the `karawaci` fixture) and skips without it.
"""

import gzip

import psycopg
import pytest

from .tiles import LAYERS, tile, tiles_over

BUDGET = 500 * 1024


def karawaci_bbox(db: psycopg.Connection) -> tuple[float, float, float, float]:
    row = db.execute(
        "SELECT st_xmin(e), st_ymin(e), st_xmax(e), st_ymax(e)"
        " FROM (SELECT st_extent(st_transform(geom, 4326)) AS e FROM network.zones) AS z"
    ).fetchone()
    assert row is not None
    return float(row[0]), float(row[1]), float(row[2]), float(row[3])


@pytest.mark.parametrize("z", [12, 13, 14, 15, 16])
def test_no_tile_over_karawaci_exceeds_500_kb_gzip(karawaci: psycopg.Connection, z: int) -> None:
    sizes = {
        (layer, *xyz): len(gzip.compress(tile(karawaci, layer, *xyz)))
        for xyz in tiles_over(karawaci_bbox(karawaci), z)
        for layer in LAYERS
    }

    assert max(sizes.values()) > 0
    assert {k: v for k, v in sizes.items() if v > BUDGET} == {}
