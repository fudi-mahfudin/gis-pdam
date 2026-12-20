"""The export files: XLSX through openpyxl, GeoPackage through GDAL (ogr2ogr), as attachments.

Both are written to a temporary file and streamed from it, so a large export never sits in
memory as a whole.
"""

import json
import subprocess
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from django.http import FileResponse
from django.utils import timezone
from openpyxl import Workbook

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
GPKG = "application/geopackage+sqlite3"

# A file download: the OpenAPI document says so, for the generated client.
FILE_RESPONSE = {
    "responses": {
        200: {
            "description": "The export file (attachment)",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    }
}  # fmt: skip

# Excel's limit on a sheet name.
SHEET_TITLE_MAX = 31


@dataclass(frozen=True)
class Sheet:
    """One sheet: a header row of `columns`, then `rows` (values in column order). `count` is
    how many of the rows are data (export_log), when rows below them (a total) are not."""

    title: str
    columns: Sequence[str]
    rows: Sequence[Sequence[Any]]
    count: int | None = None

    @property
    def row_count(self) -> int:
        return len(self.rows) if self.count is None else self.count


def cell(value: Any) -> Any:
    """A value openpyxl can write: lists and objects become their JSON text."""
    if isinstance(value, list | dict):
        return json.dumps(value, ensure_ascii=False)
    return value


def xlsx_file(sheets: Iterable[Sheet]) -> IO[bytes]:
    """The sheets as one workbook in a temporary file, rewound for reading."""
    book = Workbook(write_only=True)
    for sheet in sheets:
        page = book.create_sheet(sheet.title[:SHEET_TITLE_MAX])
        page.append(list(sheet.columns))
        for row in sheet.rows:
            page.append([cell(value) for value in row])
    file = tempfile.TemporaryFile()  # noqa: SIM115 -- FileResponse closes it once streamed
    book.save(file)
    file.seek(0)
    return file


@dataclass(frozen=True)
class GeoLayer:
    """One GeoPackage layer: GeoJSON Features (EPSG:32748) as text, one per feature."""

    name: str
    features: Iterable[str]


def gpkg_file(layers: Iterable[GeoLayer], timeout_s: float) -> IO[bytes]:
    """All `layers` in one GeoPackage in EPSG:32748, written by ogr2ogr from GeoJSON.

    Raises subprocess.TimeoutExpired past `timeout_s`.
    """
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "export.gpkg"
        for layer in layers:
            source = Path(directory) / f"{layer.name}.geojson"
            with source.open("w", encoding="utf-8") as out:
                out.write('{"type": "FeatureCollection", "features": [\n')
                for i, feature in enumerate(layer.features):
                    out.write((",\n" if i else "") + feature)
                out.write("\n]}\n")
            subprocess.run(
                [
                    "ogr2ogr", "-f", "GPKG", str(target), str(source), "-nln", layer.name,
                    "-a_srs", "EPSG:32748", "-preserve_fid",
                    *(["-update"] if target.exists() else []),
                ],
                check=True,
                capture_output=True,
                timeout=timeout_s,
            )  # fmt: skip
        # The open file outlives the directory (POSIX), and is gone once it is closed.
        return target.open("rb")


def attachment(file: IO[bytes], extension: str, content_type: str) -> FileResponse:
    """Stream `file` as a download named after the local time of the export."""
    stamp = timezone.localtime(datetime.now(tz=timezone.get_current_timezone()))
    name = f"pdam-export-{stamp:%Y%m%d-%H%M%S}.{extension}"
    return FileResponse(file, as_attachment=True, filename=name, content_type=content_type)
