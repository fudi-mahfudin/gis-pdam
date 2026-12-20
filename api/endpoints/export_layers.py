"""The header Export's request and its layers, read from `network.export_features()`."""

import json
from typing import Any, Literal, Self

from django.conf import settings
from django.db import connection, transaction
from django.http import FileResponse
from ninja import Field, Schema
from pydantic import model_validator

from endpoints.export_files import GPKG, XLSX, GeoLayer, Sheet, attachment, gpkg_file, xlsx_file
from endpoints.exporting import Budget, LogEntry

type FilterLayer = Literal[
    "pipes", "valves", "junctions", "hydrants", "bulk_meters", "pumps", "reservoirs", "sources",
    "customers",
]  # fmt: skip
type ExportLayer = FilterLayer | Literal["zones"]


class ExportRequest(Schema):
    """Layers (Pipes, each node type, Customers, Zones), the whole network or the map extent
    `bbox` [west, south, east, north] (EPSG:4326), the active filters ({layer: filter spec};
    only those of the chosen layers apply) and the format."""

    layers: list[ExportLayer] = Field(min_length=1)
    scope: Literal["whole", "extent"]
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    filters: dict[FilterLayer, dict[str, Any]] = Field(default_factory=dict)
    format: Literal["gpkg", "xlsx"]

    @model_validator(mode="after")
    def extent_has_bbox(self) -> Self:
        if (self.scope == "extent") != (self.bbox is not None):
            raise ValueError("an extent export takes a bbox, a whole-network one does not")
        if len(set(self.layers)) != len(self.layers):
            raise ValueError("a layer is listed twice")
        return self


class Features:
    """One layer of an export: its columns, then its features, read from `db/`."""

    def __init__(self, cursor: Any, body: ExportRequest, layer: ExportLayer) -> None:
        self.layer = layer
        cursor.execute("SELECT network.export_columns(%s)", [layer])
        self.columns: list[str] = cursor.fetchone()[0]
        spec = body.filters.get(layer, {}) if layer != "zones" else {}
        cursor.execute(
            "SELECT properties::text, geometry::text"
            " FROM network.export_features(%s, %s::jsonb, %s, %s)",
            [layer, json.dumps(spec), body.bbox, settings.EXPORT_MAX_FEATURES],
        )
        self.rows: list[tuple[str, str]] = cursor.fetchall()

    def values(self) -> list[list[Any]]:
        return [[json.loads(p).get(c) for c in self.columns] for p, _ in self.rows]

    def geojson(self) -> list[str]:
        """Each feature as GeoJSON text: `id` is the Feature id (the GeoPackage fid), the other
        properties in column order."""
        features = []
        for values, (_, geom) in zip(self.values(), self.rows, strict=True):
            properties = dict(zip(self.columns, values, strict=True))
            feature_id = properties.pop("id")
            text = json.dumps(properties, ensure_ascii=False)
            features.append(
                f'{{"type": "Feature", "id": {feature_id}, "properties": {text},'
                f' "geometry": {geom}}}'
            )
        return features


def read_layers(body: ExportRequest, budget: Budget) -> list[Features]:
    with transaction.atomic(), connection.cursor() as cursor:
        budget.limit(cursor)
        return [Features(cursor, body, layer) for layer in body.layers]


def write_file(body: ExportRequest, layers: list[Features], budget: Budget) -> FileResponse:
    if body.format == "xlsx":
        sheets = (Sheet(f.layer, f.columns, f.values()) for f in layers)
        return attachment(xlsx_file(sheets), "xlsx", XLSX)
    geo = (GeoLayer(f.layer, f.geojson()) for f in layers)
    return attachment(gpkg_file(geo, budget.left()), "gpkg", GPKG)


def header_entry(body: ExportRequest, layers: list[Features]) -> LogEntry:
    """The export_log row of a header Export: only the filters of its layers applied."""
    scope: dict[str, Any] = {"scope": body.scope}
    if body.bbox is not None:
        scope["bbox"] = body.bbox
    return LogEntry(
        kind="header",
        format=body.format,
        scope=scope,
        layers=list(body.layers),
        filters={k: v for k, v in body.filters.items() if k in body.layers},
        row_counts={f.layer: len(f.rows) for f in layers},
    )
