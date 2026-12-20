"""The Ninja API mounted at /api/. Its OpenAPI document generates the web/ client."""

from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI

from accounts.api import router as auth_router
from accounts.auth import Roles, require_role
from accounts.roles import ALL_ROLES
from endpoints.editing import router as editing_router
from endpoints.features import router as features_router
from endpoints.filters import router as filters_router
from network.rules import Rejected

api = NinjaAPI(
    title="PDAM Web GIS API",
    version="0.1.0",
    # Closed by default: every endpoint must declare its roles (CODING_STANDARDS.md § api/).
    auth=Roles(),
    docs_decorator=require_role(*ALL_ROLES),
)
api.add_router("/auth", auth_router)
api.add_router("/filters", filters_router)
api.add_router("/", editing_router)
api.add_router("/", features_router)


@api.exception_handler(Rejected)
def rejected(request: HttpRequest, error: Rejected) -> HttpResponse:
    """A rule code from `db/`: 422 {rule, message, feature_ids}, 409 for STALE_VERSION."""
    return api.create_response(request, error.body.model_dump(), status=error.status)
