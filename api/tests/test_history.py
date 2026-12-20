"""GET /api/{layer}/{id}/history: a feature's Edit History, newest first (S6, US-08)."""

from pathlib import Path

import pytest
from django.db import connection

from accounts.roles import Role
from tests.conftest import client_for
from tests.test_features import feature_id

STAGING = Path(__file__).parent / "staging.sql"


def history(layer: str, feature: int) -> list[dict[str, object]]:
    response = client_for(Role.VIEWER).get(f"/api/{layer}/{feature}/history")
    assert response.status_code == 200
    entries: list[dict[str, object]] = response.json()
    return entries


@pytest.fixture
def psql_user_x(db: None) -> None:
    """A DB login `x`, as `just db-user add x editor` makes, for writes as from psql."""
    with connection.cursor() as cursor:
        cursor.execute("CREATE ROLE x; GRANT network_editor TO x")


@pytest.mark.usefixtures("fixture_network", "psql_user_x")
def test_a_pipe_updated_in_psql_shows_actor_direct_and_old_to_new() -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE x")
        cursor.execute("UPDATE network.pipes SET material = 'HDPE' WHERE id = %s", [pipe])
        cursor.execute("RESET ROLE")

    newest = history("pipes", pipe)[0]

    assert newest["actor"] == "x"
    assert newest["operation"] == "direct"
    assert newest["change"] == "updated"
    assert newest["changes"] == [{"field": "material", "old": "PVC", "new": "HDPE"}]
    assert newest["geometry_changed"] is False


@pytest.mark.usefixtures("fixture_network")
def test_a_moved_node_shows_geometry_changed_not_its_coordinates() -> None:
    node = feature_id("nodes", "FIX-J5")
    with connection.cursor() as cursor:
        # The dead-end Pipe J3-J5 follows its End Node (rule 2 rewrites the endpoint).
        cursor.execute(
            "UPDATE network.nodes SET geom = st_translate(geom, 0, 0.005) WHERE id = %s", [node]
        )

    newest = history("nodes", node)[0]

    assert newest["geometry_changed"] is True
    assert newest["changes"] == []


@pytest.mark.usefixtures("fixture_network")
def test_a_feature_written_by_hand_starts_with_created() -> None:
    entries = history("pipes", feature_id("pipes", "FIX-P-J3-J5"))

    assert [entry["change"] for entry in entries] == ["created"]


@pytest.fixture
def loaded_network(db: None) -> None:
    """The Load of a small file named karawaci.gpkg (the staging rows ogr2ogr would write)."""
    with connection.cursor() as cursor:
        cursor.execute(STAGING.read_text())
        cursor.execute("SET LOCAL ROLE network_loader")
        cursor.execute(
            "SELECT network.load_from_staging(%s, true)", ["karawaci.gpkg sha256:0123abcd"]
        )
        cursor.execute("RESET ROLE")


def asset(table: str, asset_code: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id FROM network.{table} WHERE asset_code = %s", [asset_code])
        row = cursor.fetchone()
    assert row is not None
    return int(row[0])


@pytest.mark.usefixtures("loaded_network")
def test_a_freshly_loaded_feature_shows_loaded_from_the_file() -> None:
    entries = history("pipes", asset("pipes", "PIP-000001"))

    assert len(entries) == 1
    assert entries[0]["change"] == "loaded"
    assert entries[0]["operation"] == "load"
    assert entries[0]["file"] == "karawaci.gpkg"
    assert entries[0]["at"]


@pytest.mark.usefixtures("loaded_network")
def test_an_edited_loaded_feature_keeps_the_load_as_its_oldest_entry() -> None:
    pipe = asset("pipes", "PIP-000001")
    with connection.cursor() as cursor:
        cursor.execute("UPDATE network.pipes SET notes = 'relined' WHERE id = %s", [pipe])

    entries = history("pipes", pipe)

    assert [entry["change"] for entry in entries] == ["updated", "loaded"]
    assert entries[0]["changes"] == [{"field": "notes", "old": None, "new": "relined"}]


@pytest.mark.django_db
def test_history_of_an_unknown_feature_is_404() -> None:
    response = client_for(Role.VIEWER).get("/api/pipes/999999999/history")

    assert response.status_code == 404


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_reads_history(role: Role) -> None:
    pipe = feature_id("pipes", "FIX-P-J3-J5")

    assert client_for(role).get(f"/api/pipes/{pipe}/history").status_code == 200
