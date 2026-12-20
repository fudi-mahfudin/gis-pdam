"""The deliberate findings listed in the GeoPackage's `manifest` table."""

from pathlib import Path

from tests.gpkg_reader import read_layer


def manifest(path: Path, check_code: str | None = None) -> set[tuple[str, str]]:
    """(layer, feature) of the manifest entries, of one check or of all."""
    return {
        (row["layer"], row["feature"])
        for row in read_layer(path, "manifest")
        if check_code is None or row["check_code"] == check_code
    }
