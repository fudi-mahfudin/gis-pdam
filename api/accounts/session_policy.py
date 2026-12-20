"""Session lifetime (US-03): 8 h idle, 12 h at most since sign-in.

The idle limit is Django's own (`SESSION_COOKIE_AGE` with `SESSION_SAVE_EVERY_REQUEST`).
Django has no absolute limit, so the sign-in time is kept in the session and this
middleware ends any session older than `PDAM_SESSION_MAX_AGE`.
"""

from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.models import AbstractBaseUser
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

SIGNED_IN_AT = "pdam_signed_in_at"


def record_sign_in(
    sender: Any, request: HttpRequest, user: AbstractBaseUser, **kwargs: Any
) -> None:
    """`user_logged_in` receiver: stamp the session with the sign-in time."""
    request.session[SIGNED_IN_AT] = timezone.now().timestamp()


class SessionMaxAgeMiddleware:
    """Signs out a session whose sign-in is more than `PDAM_SESSION_MAX_AGE` ago."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.user.is_authenticated and self._too_old(request):
            logout(request)
        return self.get_response(request)

    @staticmethod
    def _too_old(request: HttpRequest) -> bool:
        signed_in_at = request.session.get(SIGNED_IN_AT)
        if not isinstance(signed_in_at, float):
            return True
        age = timezone.now().timestamp() - signed_in_at
        return age > settings.PDAM_SESSION_MAX_AGE.total_seconds()
