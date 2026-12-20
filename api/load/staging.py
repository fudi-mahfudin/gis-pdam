"""ogr2ogr → `staging`: import the Staging Contract layers of a GeoPackage (db/STAGING_CONTRACT.md).

The layers are appended into the tables the `staging` migration made, so their columns and
types are the contract's; `fid` is kept so a rejection can name the GeoPackage row.
"""

import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.contrib.gis.gdal import DataSource
from django.db import connection

LAYERS = ("golongan_tarif", "zones", "nodes", "pipes", "customers")


def import_file(path: Path) -> list[str]:
    """Empty `staging`, then append each contract layer of `path`; returns the layers found."""
    source = DataSource(str(path))
    present = {source[i].name for i in range(source.layer_count)}
    layers = [name for name in LAYERS if name in present]
    with connection.cursor() as cursor:
        cursor.execute("TRUNCATE " + ", ".join(f"staging.{name}" for name in LAYERS))
    for name in layers:
        subprocess.run(
            [
                "ogr2ogr", "-f", "PostgreSQL", "PG:active_schema=staging", str(path), name,
                "-nln", name, "-append", "-preserve_fid", "-t_srs", "EPSG:32748", "-dim", "XY",
                "--config", "PG_USE_COPY", "YES",
            ],
            env=os.environ | _libpq_env(),
            check=True,
        )  # fmt: skip
    return layers


def _libpq_env() -> dict[str, str]:
    """The api's database as libpq variables, so the password never shows in the process list."""
    db = settings.DATABASES["default"]
    return {
        "PGHOST": str(db["HOST"]),
        "PGPORT": str(db["PORT"] or 5432),
        "PGDATABASE": str(db["NAME"]),
        "PGUSER": str(db["USER"]),
        "PGPASSWORD": str(db["PASSWORD"]),
    }
