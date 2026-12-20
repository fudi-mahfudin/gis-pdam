"""Session login, logout and the current user (US-01)."""

from django.contrib.auth import authenticate, login, logout
from django.http import HttpRequest
from django.views.decorators.csrf import ensure_csrf_cookie
from ninja import Router, Schema, Status
from ninja.decorators import decorate_view
from ninja.errors import HttpError
from ninja.utils import check_csrf

from accounts.auth import Roles
from accounts.roles import ALL_ROLES, Role, role_of

router = Router(tags=["auth"])


class Credentials(Schema):
    username: str
    password: str


class Session(Schema):
    """The signed-in user and their role."""

    username: str
    role: Role


@router.get("/csrf", auth=None, response={204: None})
@decorate_view(ensure_csrf_cookie)
def csrf(request: HttpRequest) -> Status[None]:
    """Set the `csrftoken` cookie. Public: the login page calls it before signing in."""
    return Status(204, None)


@router.post("/login", auth=None, response={200: Session})
def sign_in(request: HttpRequest, credentials: Credentials) -> Session:
    """Sign in with username and password and start a cookie session. Public.

    A wrong password, or a user without a role, gets 401.
    """
    if check_csrf(request) is not None:
        raise HttpError(403, "CSRF check failed.")
    user = authenticate(request, username=credentials.username, password=credentials.password)
    role = role_of(user) if user is not None else None
    if user is None or role is None:
        raise HttpError(401, "Wrong username or password.")
    login(request, user)
    return Session(username=user.get_username(), role=role)


@router.post("/logout", auth=Roles(*ALL_ROLES), response={204: None})
def sign_out(request: HttpRequest) -> Status[None]:
    """End the session. Roles: admin, editor, viewer."""
    logout(request)
    return Status(204, None)


@router.get("/me", auth=Roles(*ALL_ROLES), response={200: Session})
def me(request: HttpRequest) -> Session:
    """The signed-in user and their role. Roles: admin, editor, viewer."""
    role = role_of(request.user)
    assert role is not None  # Roles() admitted the user
    return Session(username=request.user.get_username(), role=role)
