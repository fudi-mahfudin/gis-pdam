"""[ops] `just db-user` makes personal DB logins for QGIS/DBeaver (US-32, slices.md § S18)."""

import pytest

from .conftest import Stack

LAST_EDIT_OF_ZN01 = """
SELECT tx.actor, tx.operation
FROM network.audit_log AS log
JOIN network.audit_tx AS tx ON tx.txid = log.txid
WHERE log.table_name = 'zones'
  AND log.feature_id = (SELECT id FROM network.zones WHERE code = 'ZN-01')
ORDER BY log.id DESC
LIMIT 1;
"""


def make_django_user(stack: Stack, username: str) -> None:
    stack.compose_run(
        "exec", "-T", "-e", "PDAM_USER_PASSWORD=a-long-password-1",
        "api", "python", "manage.py", "ensure_user", username, "editor",
    )  # fmt: skip


def edit_as(stack: Stack, username: str, password: str, sql: str) -> str:
    """Connect over TCP with the login's password (scram-sha-256), as QGIS would."""
    return stack.compose_run(
        "exec", "-T", "-e", f"PGPASSWORD={password}", "db",
        "psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1",
        "-h", "127.0.0.1", "-U", username, "-d", stack.database, "-c", sql,
    )  # fmt: skip


def password_from(output: str) -> str:
    line = next(line for line in output.splitlines() if line.startswith("Password"))
    return line.rsplit(" ", 1)[-1]


def test_db_user_edits_appear_in_history_as_direct_and_drop_removes_it(
    stack: Stack, request: pytest.FixtureRequest
) -> None:
    if not stack.exists("to_regrole('network_editor')"):
        request.applymarker(
            pytest.mark.xfail(strict=True, reason="network_editor and audit arrive in S2")
        )
    make_django_user(stack, "budi")

    added = stack.just("db-user", "add", "budi", "editor")
    assert added.returncode == 0, added.stderr
    edit_as(
        stack,
        "budi",
        password_from(added.stdout),
        "UPDATE network.zones SET name = 'Karawaci (QGIS)' WHERE code = 'ZN-01'",
    )
    assert stack.sql(LAST_EDIT_OF_ZN01) == "budi|direct"

    dropped = stack.just("db-user", "drop", "budi")
    assert dropped.returncode == 0, dropped.stderr
    assert stack.sql("SELECT count(*) FROM pg_roles WHERE rolname = 'budi'") == "0"


def test_add_refuses_a_name_with_no_django_user(stack: Stack) -> None:
    result = stack.just("db-user", "add", "nobody", "editor")

    assert result.returncode != 0
    assert "no Django user 'nobody'" in result.stderr


def test_drop_refuses_a_role_it_did_not_create(stack: Stack) -> None:
    result = stack.just("db-user", "drop", "pdam")

    assert result.returncode != 0
    assert stack.sql("SELECT count(*) FROM pg_roles WHERE rolname = 'pdam'") == "1"
