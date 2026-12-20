"""`manage.py load_data <file.gpkg> [--replace]`: the Load, run by `just load-data`.

ogr2ogr → `staging` → `network.load_from_staging()` (dummy-data.md § Load). The Load itself
runs in one transaction as the loader role; after commit, the network tables are vacuumed
and analysed (S17), and the summary prints the feature counts and, once
`network.validation_report()` exists (S12), the findings per check.
"""

import hashlib
import time
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import DatabaseError, connection, transaction

from load.staging import import_file


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _vacuum() -> None:
    """Now, not when autovacuum gets round to it (S17): statistics for the planner, and the
    trigram (GIN) indexes' pending lists merged. Until then, at city scale, the first searches
    after a Load took over a second. Outside the Load's transaction (VACUUM cannot be in one)."""
    with connection.cursor() as cursor:
        cursor.execute(
            "VACUUM (ANALYZE) network.golongan_tarif, network.zones, network.nodes,"
            " network.pipes, network.customers, network.analysis_edges"
        )


class Command(BaseCommand):
    help = "Load a GeoPackage meeting the Staging Contract into the network (one transaction)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", type=Path)
        parser.add_argument(
            "--replace", action="store_true", help="replace the network and its Edit History"
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path = options["file"]
        if not path.is_file():
            raise CommandError(f"{path}: no such file")
        started = time.monotonic()
        source = f"{path.name} sha256:{sha256(path)}"
        import_file(path)
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE network_loader")
                cursor.execute(
                    "SELECT layer, features FROM network.load_from_staging(%s, %s)",
                    [source, options["replace"]],
                )
                counts = cursor.fetchall()
        except DatabaseError as error:
            # The Load names its rule code and the staging row; nothing was written.
            diag = getattr(error.__cause__, "diag", None)
            rule = getattr(diag, "message_detail", None) or "Load failed"
            message = getattr(diag, "message_primary", None) or str(error)
            raise CommandError(f"{rule}: {message}") from error
        _vacuum()
        self.stdout.write(f"Loaded {source} in {time.monotonic() - started:.0f} s")
        for layer, features in counts:
            self.stdout.write(f"  {layer:<15} {features:>8}")
        self._findings()

    def _findings(self) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regprocedure('network.validation_report()') IS NOT NULL")
            row = cursor.fetchone()
            if row is None or not row[0]:
                return
            cursor.execute(
                "SELECT check_code, count(*) FROM network.validation_report()"
                " GROUP BY check_code ORDER BY check_code"
            )
            findings = cursor.fetchall()
        self.stdout.write("Validation Report findings (they never fail a Load):")
        for check_code, count in findings:
            self.stdout.write(f"  {check_code:<24} {count:>8}")
