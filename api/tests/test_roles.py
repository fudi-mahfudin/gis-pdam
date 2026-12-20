"""Role checks per endpoint: Admin, Editor, Viewer, and a user with no role."""

import pytest

from accounts.roles import Role
from tests.conftest import client_for

TILE = "/tiles/zones/11/1630/1059.pbf"


@pytest.mark.django_db
@pytest.mark.parametrize("role", list(Role))
def test_every_role_reads_me_and_the_openapi_document(role: Role) -> None:
    client = client_for(role)

    assert client.get("/api/auth/me").json()["role"] == role
    assert client.get("/api/openapi.json").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/api/auth/me", "/api/openapi.json", TILE])
def test_a_user_without_a_role_is_403(path: str) -> None:
    assert client_for(None).get(path).status_code == 403


@pytest.mark.django_db
def test_role_groups_exist() -> None:
    from django.contrib.auth.models import Group

    assert set(Group.objects.values_list("name", flat=True)) >= {"admin", "editor", "viewer"}
