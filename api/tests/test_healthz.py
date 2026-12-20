"""GET /healthz backs the Compose healthcheck and needs no session."""

import pytest
from django.test import Client


@pytest.mark.django_db
def test_healthz_reports_db_ok_without_a_session() -> None:
    response = Client().get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}
