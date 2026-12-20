"""django-axes hooks (US-01): the client address behind the proxy, and the lockout reply."""

from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse

LOCKED_MESSAGE = "Too many failed sign-ins. Try again in 15 minutes."


def client_ip(request: HttpRequest) -> str | None:
    """The browser's address: Caddy overwrites X-Forwarded-For with the peer it saw.

    Caddy trusts no upstream proxy by default, so the header holds exactly one address and
    a client cannot forge it. Without the header (tests, direct access) use REMOTE_ADDR.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return str(forwarded).split(",")[-1].strip()
    remote = request.META.get("REMOTE_ADDR")
    return str(remote) if remote else None


def lockout_response(
    request: HttpRequest, original_response: HttpResponse | None, credentials: Any
) -> HttpResponse:
    """429 for a locked user+IP: JSON for /api (Ninja's error shape), text elsewhere (admin)."""
    if request.path.startswith("/api/"):
        return JsonResponse({"detail": LOCKED_MESSAGE}, status=429)
    return HttpResponse(LOCKED_MESSAGE, status=429, content_type="text/plain")
