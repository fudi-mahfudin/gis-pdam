"""Rule codes raised by `db/` and their HTTP mapping (architecture.md § Editing pipeline, step 5).

`db/` raises each rejection with its code in DETAIL (and, optionally, HINT
`{"feature_ids": [...]}`). api/ never invents a rejection: a DETAIL that is not a catalogued
code is a bug and propagates as a 500 (CODING_STANDARDS.md § Rejections and rule codes).
"""

import json
from typing import Any

from django.db import Error
from ninja import Schema

# docs/spec/schema.md § Rule codes.
RULE_CODES = frozenset(
    {
        "ENDPOINT_WITHOUT_NODE",
        "NODE_DEGREE",
        "MERGE_MISMATCH",
        "PIPE_HAS_CUSTOMERS",
        "PIPE_HAS_ACTIVE_CUSTOMERS",
        "CUSTOMER_PIPE_STATUS",
        "CUSTOMER_PIPE_CLASS",
        "ZONE_OVERLAP",
        "INVALID_VALUE",
        "NODE_HAS_PIPES",
        "STALE_VERSION",
        "FEATURE_NOT_FOUND",
        "POINT_NOT_ON_PIPE",
        "NO_PIPE_NEARBY",
        "NOMOR_SAMBUNGAN_TAKEN",
        "NOMOR_SAMBUNGAN_MISSING",
        "INVALID_ASSET_CODE",
        "ASSET_CODE_TAKEN",
        "NETWORK_NOT_EMPTY",
        "INVALID_FILTER",
    }
)


class RejectionBody(Schema):
    """A rejected write: its rule code, a plain message and the features it is about."""

    rule: str
    message: str
    feature_ids: list[int]


class Rejected(Exception):  # noqa: N818 the domain word: a write is "rejected"
    """A write `db/` rejected with a catalogued rule code."""

    def __init__(self, body: RejectionBody) -> None:
        super().__init__(f"{body.rule}: {body.message}")
        self.body = body

    @property
    def status(self) -> int:
        return 409 if self.body.rule == "STALE_VERSION" else 422


def rejection(error: Error) -> Rejected | None:
    """The rejection `error` carries, or None if it is not a catalogued rule code."""
    diag: Any = getattr(error.__cause__, "diag", None)
    rule = getattr(diag, "message_detail", None)
    if rule not in RULE_CODES:
        return None
    hint = getattr(diag, "message_hint", None)
    feature_ids = json.loads(hint).get("feature_ids") or [] if hint else []
    message = getattr(diag, "message_primary", None) or str(error)
    return Rejected(RejectionBody(rule=rule, message=message, feature_ids=feature_ids))
