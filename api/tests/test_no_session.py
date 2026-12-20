"""S1: with no session, /api and /tiles answer 401 and pages redirect to their login page."""

import pytest
from django.test import Client

TILES = [f"/tiles/{layer}/16/52174/33896.pbf" for layer in ("zones", "pipes", "nodes", "customers")]


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/api/auth/me", "/api/openapi.json", "/api/docs", *TILES])
def test_api_and_tiles_answer_401(path: str) -> None:
    assert Client().get(path).status_code == 401


@pytest.mark.django_db
def test_logout_without_a_session_answers_401() -> None:
    assert Client().post("/api/auth/logout").status_code == 401


@pytest.mark.django_db
def test_admin_page_redirects_to_its_login_page() -> None:
    response = Client().get("/admin/")

    assert response.status_code == 302
    assert response["Location"] == "/admin/login/?next=/admin/"
