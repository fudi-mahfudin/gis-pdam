"""DB roles: the audit is append-only, the viewer only reads, and only the loader skips audit."""

import psycopg
import pytest

from .network import add_customer, add_node, add_pipe, scalar


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE network.audit_log SET actor = 'x'",
        "DELETE FROM network.audit_log",
        "UPDATE network.audit_tx SET actor = 'x'",
        "DELETE FROM network.audit_tx",
    ],
)
def test_network_editor_cannot_change_the_audit(db: psycopg.Connection, statement: str) -> None:
    add_node(db, "Junction", 0, 0)
    db.execute("SET LOCAL ROLE network_editor")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute(statement.encode())


def test_network_editor_writes_features_and_reads_the_audit(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_editor")
    node = add_node(db, "Junction", 0, 0)
    db.execute("UPDATE network.nodes SET notes = 'x' WHERE id = %s", (node,))
    pipe = add_pipe(db, node, add_node(db, "Junction", 100, 0), (0, 0), (100, 0))
    add_customer(db, pipe, "KRW-01-000001")

    assert (
        scalar(
            db,
            "SELECT count(*) FROM network.audit_log WHERE table_name = 'nodes' AND feature_id = %s",
            (node,),
        )
        == 2
    )


def test_network_viewer_cannot_write_features(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_viewer")
    assert scalar(db, "SELECT count(*) >= 0 FROM network.nodes")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        add_node(db, "Junction", 0, 0)


def test_loader_skips_per_row_audit(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_loader")
    db.execute("SELECT set_config('app.skip_audit', 'on', true)")
    node = add_node(db, "Junction", 0, 0)

    assert (
        scalar(
            db,
            "SELECT count(*) FROM network.audit_log WHERE table_name = 'nodes' AND feature_id = %s",
            (node,),
        )
        == 0
    )


def test_only_the_loader_may_skip_audit(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_editor")
    db.execute("SELECT set_config('app.skip_audit', 'on', true)")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        add_node(db, "Junction", 0, 0)


@pytest.mark.parametrize("role", ["network_viewer", "network_editor", "network_loader"])
def test_db_logins_cannot_read_the_export_log(db: psycopg.Connection, role: str) -> None:
    # prd.md § Retention: export_log is Admin-only (Django admin, through the api's own role).
    db.execute(f"SET LOCAL ROLE {role}".encode())

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("SELECT count(*) FROM network.export_log")


def test_a_new_network_table_is_not_readable_until_granted(db: psycopg.Connection) -> None:
    # No default privilege: a future log table is not exposed to the DB logins by accident.
    db.execute("CREATE TABLE network.some_new_log (id bigint)")
    db.execute("SET LOCAL ROLE network_viewer")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("SELECT count(*) FROM network.some_new_log")
