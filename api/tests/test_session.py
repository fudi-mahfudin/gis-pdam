"""Session login and logout through /api/auth (US-01)."""

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import PASSWORD, make_user


def sign_in(client: Client, username: str, password: str) -> int:
    response = client.post(
        "/api/auth/login",
        {"username": username, "password": password},
        content_type="application/json",
    )
    return response.status_code


@pytest.mark.django_db
def test_viewer_signs_in_and_sees_their_role() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()

    assert sign_in(client, "siti", PASSWORD) == 200
    assert client.get("/api/auth/me").json() == {"username": "siti", "role": "viewer"}


@pytest.mark.django_db
def test_wrong_password_is_401() -> None:
    make_user("siti", Role.VIEWER)

    assert sign_in(Client(), "siti", "not-the-password") == 401


@pytest.mark.django_db
def test_user_without_a_role_cannot_sign_in() -> None:
    make_user("tamu", None)

    assert sign_in(Client(), "tamu", PASSWORD) == 401


@pytest.mark.django_db
def test_sign_in_needs_the_csrf_token() -> None:
    make_user("siti", Role.VIEWER)

    assert sign_in(Client(enforce_csrf_checks=True), "siti", PASSWORD) == 403


@pytest.mark.django_db
def test_csrf_endpoint_sets_the_cookie() -> None:
    client = Client()

    assert client.get("/api/auth/csrf").status_code == 204
    assert "csrftoken" in client.cookies


@pytest.mark.django_db
def test_logout_ends_the_session() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()
    sign_in(client, "siti", PASSWORD)

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
