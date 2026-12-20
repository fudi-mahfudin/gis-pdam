"""The Validation Report (S12, US-18): `network.validation_report()` behind POST /api/validation.

The checks live in `db/` (ADR 0003); this module checks roles and serialises.
"""

import json
from typing import Any, Literal

from django.db import connection
from django.http import HttpRequest
from ninja import Field, Router, Schema

from accounts.auth import Roles
from accounts.roles import Role

router = Router(tags=["validation"], auth=Roles(Role.ADMIN, Role.EDITOR))


class FindingFeature(Schema):
    """The reported feature: `code` is its Asset Code or Nomor Sambungan."""

    layer: Literal["nodes", "pipes", "customers"]
    id: int
    code: str
    bbox: list[float] = Field(description="[west, south, east, north] in EPSG:4326")


class Finding(Schema):
    """One finding of the Validation Report (schema.md § Validation Report checks)."""

    check_code: str
    severity: Literal["Error", "Warning"]
    feature: FindingFeature
    message: str


@router.post("", response=list[Finding], operation_id="validate")
def validate(request: HttpRequest) -> list[dict[str, Any]]:
    """Run the 8 Validation Report checks over the whole network (filters do not apply).

    Findings break no enforced rule, so this never rejects. Roles: Editor, Admin.
    """
    with connection.cursor() as cursor:
        # Django hands jsonb back as text.
        cursor.execute(
            "SELECT check_code, severity, feature::text, message FROM network.validation_report()"
        )
        rows = cursor.fetchall()
    return [
        {"check_code": code, "severity": severity, "feature": json.loads(feature), "message": msg}
        for code, severity, feature, msg in rows
    ]
