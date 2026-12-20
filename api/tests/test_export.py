"""POST /api/export: the header Export, GeoPackage or XLSX, logged (slices.md § S16, US-27)."""

import io
import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from django.contrib.gis.gdal import DataSource
from django.db import connection
from django.test import Client, override_settings
from openpyxl import load_workbook

from accounts.roles import Role
from tests.conftest import client_for

# The fixture network (db/fixtures/network.sql) lies at about 106.603 E, 6.188 S. This extent
# holds the loop and the dead end (y 200-300 m) but not the Source and Reservoir (y 0-100 m).
LOOP_EXTENT = [106.6025, -6.1863, 106.6050, -6.1850]


def export(client: Client, body: dict[str, Any]) -> Any:
    return client.post("/api/export", body, content_type="application/json")


def pipe_ids(where: str = "true") -> set[int]:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id FROM network.pipes WHERE {where}")
        return {int(row[0]) for row in cursor.fetchall()}


def last_log() -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT to_jsonb(l)::text FROM network.export_log AS l ORDER BY id DESC LIMIT 1"
        )
        row = cursor.fetchone()
    assert row is not None
    log: dict[str, Any] = json.loads(row[0])
    return log


def log_count() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM network.export_log")
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


def gpkg(content: bytes) -> DataSource:
    path = Path(tempfile.mkdtemp()) / "export.gpkg"
    path.write_bytes(content)
    return DataSource(str(path))


@pytest.mark.usefixtures("fixture_network")
def test_pipes_in_the_extent_with_a_material_filter_as_geopackage() -> None:
    body = {
        "layers": ["pipes"],
        "scope": "extent",
        "bbox": LOOP_EXTENT,
        "filters": {"pipes": {"material": ["PVC"]}},
        "format": "gpkg",
    }

    response = export(client_for(Role.VIEWER), body)

    assert response.status_code == 200
    assert "attachment" in response["Content-Disposition"]
    layer = gpkg(b"".join(response.streaming_content))["pipes"]
    assert layer.srs is not None
    assert layer.srs.srid == 32748
    # The six PVC Pipes of the loop and the dead end; the DCIP ones lie south of the extent.
    assert {f.fid for f in layer} == pipe_ids("material = 'PVC'")
    assert len(layer) == 6


@pytest.mark.usefixtures("fixture_network")
def test_xlsx_has_one_sheet_per_layer_with_lon_lat_and_no_pipe_geometry() -> None:
    body = {"layers": ["pipes", "valves", "customers"], "scope": "whole", "format": "xlsx"}

    response = export(client_for(Role.VIEWER), body)

    assert response.status_code == 200
    book = load_workbook(io.BytesIO(b"".join(response.streaming_content)), read_only=True)
    assert book.sheetnames == ["pipes", "valves", "customers"]
    pipes = list(book["pipes"].values)
    assert "length_m" in pipes[0]
    assert not {"geom", "geometry", "lon", "lat"} & set(pipes[0])
    assert len(pipes) - 1 == len(pipe_ids())
    valves = list(book["valves"].values)
    assert {"lon", "lat"} <= set(valves[0])
    assert len(valves) == 2


@pytest.mark.usefixtures("fixture_network")
def test_every_export_writes_one_export_log_row() -> None:
    body = {
        "layers": ["pipes", "customers"],
        "scope": "extent",
        "bbox": LOOP_EXTENT,
        "filters": {"pipes": {"material": ["PVC"]}, "valves": {"operable": [True]}},
        "format": "xlsx",
    }
    before = log_count()

    export(client_for(Role.VIEWER), body)

    assert log_count() == before + 1
    log = last_log()
    assert log["actor"] == "user-viewer"
    assert log["kind"] == "header"
    assert log["layers"] == ["pipes", "customers"]
    assert log["table_name"] is None
    assert log["format"] == "xlsx"
    assert log["scope"] == {"scope": "extent", "bbox": LOOP_EXTENT}
    # Only the filters of the exported layers applied.
    assert log["filters"] == {"pipes": {"material": ["PVC"]}}
    assert log["row_counts"] == {"pipes": 6, "customers": 1}


@pytest.mark.usefixtures("fixture_network")
@override_settings(EXPORT_MAX_FEATURES=5)
def test_an_export_over_the_cap_is_rejected_with_the_documented_message() -> None:
    before = log_count()

    response = export(
        client_for(Role.VIEWER), {"layers": ["pipes"], "scope": "whole", "format": "gpkg"}
    )

    assert response.status_code == 422
    assert response.json()["rule"] == "EXPORT_TOO_LARGE"
    assert "narrow the filters/extent or use QGIS" in response.json()["message"]
    assert log_count() == before


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        {"layers": [], "scope": "whole", "format": "xlsx"},
        {"layers": ["pipes"], "scope": "extent", "format": "xlsx"},
        {"layers": ["roads"], "scope": "whole", "format": "xlsx"},
        {"layers": ["pipes"], "scope": "whole", "format": "shp"},
    ],
)
def test_a_malformed_request_is_422(body: dict[str, Any]) -> None:
    assert export(client_for(Role.VIEWER), body).status_code == 422


@pytest.mark.django_db
def test_a_malformed_filter_is_422_invalid_filter() -> None:
    body = {
        "layers": ["pipes"],
        "scope": "whole",
        "filters": {"pipes": {"colour": ["red"]}},
        "format": "xlsx",
    }

    response = export(client_for(Role.VIEWER), body)

    assert response.status_code == 422
    assert response.json()["rule"] == "INVALID_FILTER"


@pytest.mark.usefixtures("fixture_zones")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_exports(role: Role) -> None:
    body = {"layers": ["zones"], "scope": "whole", "format": "gpkg"}

    response = export(client_for(role), body)

    assert response.status_code == 200
    assert len(gpkg(b"".join(response.streaming_content))["zones"]) == 2


@pytest.mark.django_db
def test_no_role_and_no_session_are_refused() -> None:
    body = {"layers": ["zones"], "scope": "whole", "format": "gpkg"}

    assert export(client_for(None), body).status_code == 403
    assert export(Client(), body).status_code == 401
