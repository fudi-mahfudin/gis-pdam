"""A write PostgreSQL aborts for a concurrent one (deadlock, serialization failure) is a 409 the
editor can retry, never a 500 (schema.md rule 11, code review S2)."""

import pytest
from django.db import connection

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_features import feature_id
from tests.test_saving import patch


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("sqlstate", ["deadlock_detected", "serialization_failure"])
def test_a_write_aborted_by_a_concurrent_one_is_409_concurrent_write(sqlstate: str) -> None:
    # Two real sessions cannot overlap inside this test's transaction, so PostgreSQL's abort is
    # raised by a trigger that lives (and is rolled back) with the test.
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE FUNCTION public.abort_as_concurrent() RETURNS trigger LANGUAGE plpgsql AS"
            f" $$BEGIN RAISE EXCEPTION USING ERRCODE = '{sqlstate}'; END;$$"
        )
        cursor.execute(
            "CREATE TRIGGER abort_as_concurrent BEFORE UPDATE ON network.pipes"
            " FOR EACH ROW EXECUTE FUNCTION public.abort_as_concurrent()"
        )
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    response = patch(
        client_for(Role.EDITOR), f"/api/pipes/{pipe}", {"version": 1, "attributes": {"notes": "x"}}
    )

    assert response.status_code == 409, response.content
    assert response.json()["rule"] == "CONCURRENT_WRITE"
    assert response.json()["feature_ids"] == []
