"""Role checks for Ninja endpoints and plain Django views.

No session → 401. A session without one of the endpoint's roles → 403.
"""

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from ninja.errors import HttpError
from ninja.security import SessionAuth

from accounts.roles import Role, role_of


class Roles(SessionAuth):
    """Ninja auth that admits a session user holding one of `roles`.

    `Roles()` with no roles admits nobody: it is the API's default, so an endpoint that
    forgets to declare its roles is closed rather than open (CODING_STANDARDS.md § api/).
    """

    def __init__(self, *roles: Role) -> None:
        super().__init__()
        self.roles = frozenset(roles)

    def authenticate(self, request: HttpRequest, key: str | None) -> Any:
        if not request.user.is_authenticated:
            return None
        if role_of(request.user) not in self.roles:
            raise HttpError(403, "Your role may not use this endpoint.")
        return request.user


type View = Callable[..., HttpResponse]


def require_role(*roles: Role) -> Callable[[View], View]:
    """The same check as `Roles`, for plain Django views such as tiles."""
    allowed = frozenset(roles)

    def decorator(view: View) -> View:
        @wraps(view)
        def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            if not request.user.is_authenticated:
                return JsonResponse({"detail": "Unauthorized"}, status=401)
            if role_of(request.user) not in allowed:
                return JsonResponse({"detail": "Forbidden"}, status=403)
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
