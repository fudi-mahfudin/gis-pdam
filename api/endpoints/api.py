"""The Ninja API mounted at /api/. Its OpenAPI document generates the web/ client."""

from ninja import NinjaAPI

from accounts.api import router as auth_router
from accounts.auth import Roles, require_role
from accounts.roles import ALL_ROLES
from endpoints.analysis import router as analysis_router
from endpoints.customers import add_customer_routes
from endpoints.customers import router as customers_router
from endpoints.editing import router as editing_router
from endpoints.export import router as export_router
from endpoints.features import router as features_router
from endpoints.filters import router as filters_router
from endpoints.reports import router as reports_router
from endpoints.rules import install as install_rule_codes
from endpoints.saving import add_write_routes
from endpoints.search import router as search_router
from endpoints.validation import router as validation_router

api = NinjaAPI(
    title="PDAM Web GIS API",
    version="0.1.0",
    # Closed by default: every endpoint must declare its roles (CODING_STANDARDS.md § api/).
    auth=Roles(),
    docs_decorator=require_role(*ALL_ROLES),
)
api.add_router("/auth", auth_router)
api.add_router("/analysis", analysis_router)
api.add_router("/filters", filters_router)
api.add_router("/search", search_router)
api.add_router("/reports", reports_router)
api.add_router("/validation", validation_router)
api.add_router("/export", export_router)
api.add_router("/", editing_router)
api.add_router("/", customers_router)
add_customer_routes(features_router)
add_write_routes(features_router)
api.add_router("/", features_router)
install_rule_codes(api)
