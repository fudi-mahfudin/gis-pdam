"""GET /api/search: the header search box over `network.search()` (slices.md § S13)."""

import pytest
from django.test import Client

from accounts.roles import Role
from tests.conftest import client_for


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_searches(role: Role) -> None:
    response = client_for(role).get("/api/search", {"q": "budi"})

    assert response.status_code == 200
    (hit,) = response.json()
    assert hit["layer"] == "customers"
    assert hit["code"] == "KRW-01-000001"
    assert hit["label"] == "Budi Santoso"
    assert hit["matched"] == "name"
    assert len(hit["bbox"]) == 4


@pytest.mark.usefixtures("fixture_network")
def test_the_limit_caps_the_results_at_most_500() -> None:
    client = client_for(Role.VIEWER)

    assert len(client.get("/api/search?q=FIX-&limit=3").json()) == 3
    assert len(client.get("/api/search", {"q": "FIX-"}).json()) == 10
    assert client.get("/api/search?q=FIX-&limit=501").status_code == 422
    assert client.get("/api/search?q=FIX-&limit=0").status_code == 422


@pytest.mark.django_db
def test_without_a_session_or_role_search_is_refused() -> None:
    assert Client().get("/api/search", {"q": "x"}).status_code == 401
    assert client_for(None).get("/api/search", {"q": "x"}).status_code == 403
