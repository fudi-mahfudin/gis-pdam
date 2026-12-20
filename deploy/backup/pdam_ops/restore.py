"""`just restore <file> [database]` (US-31): restore a dump into an empty database.

The target must not exist (it is created) or hold no tables of its own. Restoring over a
live database is refused: the operator stops the stack and starts from an empty `db`
volume first (deploy/OPERATIONS.md § Restore).

The dump's `.roles.sql` companion, when present, recreates the roles the dump's grants
need (network_editor, network_viewer, the loader and `just db-user` logins) on a new
cluster. Roles that already exist are left as they are, and so is the bootstrap superuser.
"""

import os
import re
from pathlib import Path

from pdam_ops.pg import OpsError, psql, run

ROLE_STATEMENT = re.compile(r'^(?:CREATE|ALTER|COMMENT ON) ROLE ("(?:[^"]|"")+"|[^\s;]+)')

OWN_TABLES = """
SELECT count(*)
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p')
  AND n.nspname <> 'information_schema' AND n.nspname NOT LIKE 'pg\\_%'
  AND NOT EXISTS (
      SELECT 1 FROM pg_depend AS d
      WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e'
  );
"""


def role_name(token: str) -> str:
    return token[1:-1].replace('""', '"') if token.startswith('"') else token


def roles_script(roles_sql: str, existing: set[str], superuser: str) -> str:
    """`roles_sql` without the statements about roles that exist already or the superuser."""
    kept = []
    for line in roles_sql.splitlines():
        match = ROLE_STATEMENT.match(line)
        if match and role_name(match.group(1)) in existing | {superuser}:
            continue
        kept.append(line)
    return "\n".join(kept) + "\n"


def restore_roles(roles_file: Path) -> None:
    existing = set(psql("SELECT rolname FROM pg_roles").splitlines())
    script = roles_script(roles_file.read_text(), existing, os.environ["PGUSER"])
    run(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "--single-transaction"], stdin=script)


def prepare_target(database: str) -> None:
    """Create `database`, or check that it holds no tables of its own."""
    exists = psql("SELECT count(*) FROM pg_database WHERE datname = :'db'", {"db": database})
    if exists == "0":
        run(["createdb", database])
        return
    if psql(OWN_TABLES, database=database) != "0":
        raise OpsError(
            f"database {database!r} is not empty; restore only into an empty database "
            "(see deploy/OPERATIONS.md § Restore)"
        )


def restore(dump: Path, database: str) -> None:
    """Restore `dump` (pg_dump -Fc) into the empty or new `database`, all or nothing."""
    if not dump.is_file():
        raise OpsError(f"no such dump: {dump}")
    run(["pg_restore", "--list", str(dump)])
    prepare_target(database)
    roles_file = dump.with_name(dump.name.removesuffix(".dump") + ".roles.sql")
    if roles_file.is_file():
        restore_roles(roles_file)
    run(["pg_restore", "--exit-on-error", "--single-transaction", "--dbname", database, str(dump)])
