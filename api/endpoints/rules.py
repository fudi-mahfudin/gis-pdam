"""Rule codes raised by `db/` → HTTP (CODING_STANDARDS.md § Rejections and rule codes).

A rejection carries its rule code in DETAIL, and may name its features in HINT as
`{"feature_ids": [...]}` (`network.reject(rule, message, feature_ids)`). It becomes 422
`{rule, message, feature_ids}`, or 409 for `STALE_VERSION`. A transaction PostgreSQL aborts
for a concurrent one (deadlock 40P01, serialization failure 40001) is a 409 `CONCURRENT_WRITE`:
nothing was written and the editor may retry. Any other database error is not ours to guess
at and stays a 500.
"""

import json

import psycopg
from django.db import Error
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI, Schema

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
        "HYDRANT_NOT_ON_DEAD_END",
        "NO_PIPE_NEARBY",
        "NOMOR_SAMBUNGAN_TAKEN",
        "NOMOR_SAMBUNGAN_MISSING",
        "INVALID_ASSET_CODE",
        "ASSET_CODE_TAKEN",
        "NETWORK_NOT_EMPTY",
        "INVALID_FILTER",
        "INVALID_GROUP_BY",
        "EXPORT_TOO_LARGE",
        "CONCURRENT_WRITE",
    }
)
# PostgreSQL's own aborts of a transaction for a concurrent one (SQLSTATE class 40).
CONCURRENT = (psycopg.errors.DeadlockDetected, psycopg.errors.SerializationFailure)
CONCURRENT_MESSAGE = "Another edit was saved at the same time: nothing was saved, try again"


class Rejection(Schema):
    """A write or request `db/` rejected, by rule code (schema.md § Rule codes)."""

    rule: str
    message: str
    feature_ids: list[int]


def rule_code(error: Error) -> str | None:
    """The catalogued rule code of a `db/` rejection, else None."""
    diag = getattr(error.__cause__, "diag", None)
    code = getattr(diag, "message_detail", None)
    return code if code in RULE_CODES else None


def feature_ids(diag: object) -> list[int]:
    """The ids a rejection names in its HINT, if any."""
    hint = getattr(diag, "message_hint", None)
    if not hint:
        return []
    ids: list[int] = json.loads(hint).get("feature_ids") or []
    return ids


def install(api: NinjaAPI) -> None:
    """Map `db/` rejections to 422/409, and concurrent aborts to 409, on every endpoint."""

    # Ninja types the handler's error as the exception or its class.
    def rejected(request: HttpRequest, error: Error | type[Error]) -> HttpResponse:
        if isinstance(error, Error) and isinstance(error.__cause__, CONCURRENT):
            body = Rejection(rule="CONCURRENT_WRITE", message=CONCURRENT_MESSAGE, feature_ids=[])
            return api.create_response(request, body.model_dump(), status=409)
        rule = rule_code(error) if isinstance(error, Error) else None
        if rule is None:
            raise error
        diag = getattr(error.__cause__, "diag", None)
        message = getattr(diag, "message_primary", "")
        body = Rejection(rule=rule, message=message, feature_ids=feature_ids(diag))
        status = 409 if rule == "STALE_VERSION" else 422
        return api.create_response(request, body.model_dump(), status=status)

    api.add_exception_handler(Error, rejected)
