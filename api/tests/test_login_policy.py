"""Login lockout (US-01), session lifetime (US-03) and the password policy (S18)."""

from datetime import timedelta

import pytest
import time_machine
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import Client
from django.utils import timezone

from accounts.roles import Role
from tests.conftest import PASSWORD, make_user


def sign_in(client: Client, password: str, ip: str = "10.0.0.5") -> int:
    response = client.post(
        "/api/auth/login",
        {"username": "siti", "password": password},
        content_type="application/json",
        REMOTE_ADDR=ip,
    )
    return response.status_code


def fail_five_times(client: Client) -> None:
    for _ in range(5):
        sign_in(client, "not-the-password")


@pytest.mark.django_db
def test_sixth_attempt_after_five_failures_is_locked_even_with_the_right_password() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()
    fail_five_times(client)

    assert sign_in(client, PASSWORD) == 429


@pytest.mark.django_db
def test_four_failures_do_not_lock() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()
    for _ in range(4):
        sign_in(client, "not-the-password")

    assert sign_in(client, PASSWORD) == 200


@pytest.mark.django_db
def test_lockout_lifts_after_15_minutes() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()
    start = timezone.now()
    with time_machine.travel(start, tick=False):
        fail_five_times(client)
    with time_machine.travel(start + timedelta(minutes=14), tick=False):
        assert sign_in(client, PASSWORD) == 429
    with time_machine.travel(start + timedelta(minutes=15, seconds=1), tick=False):
        assert sign_in(client, PASSWORD) == 200


@pytest.mark.django_db
def test_lockout_is_per_user_and_ip() -> None:
    make_user("siti", Role.VIEWER)
    client = Client()
    fail_five_times(client)

    assert sign_in(client, PASSWORD, ip="10.0.0.6") == 200


@pytest.mark.django_db
def test_behind_the_proxy_the_forwarded_address_counts() -> None:
    make_user("siti", Role.VIEWER)
    client = Client(HTTP_X_FORWARDED_FOR="192.168.1.20")
    fail_five_times(client)

    other_pc = Client(HTTP_X_FORWARDED_FOR="192.168.1.21")
    assert sign_in(client, PASSWORD) == 429
    assert sign_in(other_pc, PASSWORD) == 200


def signed_in_client() -> Client:
    make_user("siti", Role.VIEWER)
    client = Client()
    assert sign_in(client, PASSWORD) == 200
    return client


def me(client: Client) -> int:
    return client.get("/api/auth/me").status_code


@pytest.mark.django_db
def test_session_idle_for_8_hours_is_expired() -> None:
    start = timezone.now()
    with time_machine.travel(start, tick=False):
        client = signed_in_client()
    with time_machine.travel(start + timedelta(hours=8, seconds=1), tick=False):
        assert me(client) == 401


@pytest.mark.django_db
def test_activity_keeps_the_session_alive_past_8_hours() -> None:
    start = timezone.now()
    with time_machine.travel(start, tick=False):
        client = signed_in_client()
    with time_machine.travel(start + timedelta(hours=7), tick=False):
        assert me(client) == 200
    with time_machine.travel(start + timedelta(hours=11), tick=False):
        assert me(client) == 200


@pytest.mark.django_db
def test_session_ends_after_12_hours_even_when_active() -> None:
    start = timezone.now()
    with time_machine.travel(start, tick=False):
        client = signed_in_client()
    for hours in (4, 8, 11):
        with time_machine.travel(start + timedelta(hours=hours), tick=False):
            assert me(client) == 200
    with time_machine.travel(start + timedelta(hours=12, seconds=1), tick=False):
        assert me(client) == 401


@pytest.mark.parametrize(("password", "accepted"), [("nine-char", False), ("ten-chars!", True)])
def test_passwords_need_at_least_10_characters(password: str, accepted: bool) -> None:
    try:
        validate_password(password)
    except ValidationError:
        assert not accepted
    else:
        assert accepted


@pytest.mark.django_db
def test_admin_can_see_and_clear_lockouts_in_admin() -> None:
    make_user("siti", Role.VIEWER)
    fail_five_times(Client())
    admin = Client()
    admin.force_login(make_user("kepala", Role.ADMIN))

    response = admin.get("/admin/axes/accessattempt/")

    assert response.status_code == 200
    assert b"siti" in response.content
