"""US-02: an Admin creates a user and assigns a role group in /admin/."""

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from accounts.roles import Role
from tests.conftest import PASSWORD, make_user


def admin_login(username: str) -> Client:
    client = Client()
    response = client.post(
        "/admin/login/?next=/admin/", {"username": username, "password": PASSWORD}
    )
    assert response.status_code == 302, "admin login failed"
    return client


@pytest.mark.django_db
def test_admin_creates_a_user_with_a_role() -> None:
    make_user("kepala", Role.ADMIN)
    client = admin_login("kepala")
    viewer = Group.objects.get(name="viewer")

    response = client.post(
        "/admin/auth/user/add/",
        {
            "username": "budi",
            "usable_password": "true",
            "password1": "a-long-new-password",
            "password2": "a-long-new-password",
            "groups": [viewer.pk],
        },
    )

    assert response.status_code == 302
    budi = User.objects.get(username="budi")
    assert list(budi.groups.values_list("name", flat=True)) == ["viewer"]
    assert budi.check_password("a-long-new-password")


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.EDITOR, Role.VIEWER])
def test_editors_and_viewers_cannot_use_admin(role: Role) -> None:
    make_user("petugas", role)
    client = Client()

    response = client.post(
        "/admin/login/?next=/admin/", {"username": "petugas", "password": PASSWORD}
    )

    assert response.status_code == 200  # the login form again, with an error
    assert client.get("/admin/").status_code == 302
