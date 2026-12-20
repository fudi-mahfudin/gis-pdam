"""Thin wrappers over the PostgreSQL client tools in the image.

Connection settings come from the libpq environment (PGHOST, PGUSER, PGPASSWORD,
PGDATABASE) set by compose. Values are passed to psql as variables read with `\\getenv`,
so the SQL quotes them (`:'value'`, `:"identifier"`) and nothing is spliced into SQL text.
"""

import os
import subprocess
from collections.abc import Mapping, Sequence


class OpsError(Exception):
    """A refusal or failure to report to the operator (exit status 1, no traceback)."""


def run(args: Sequence[str], stdin: str | None = None, env: Mapping[str, str] | None = None) -> str:
    """Run a client tool; raise OpsError with its stderr if it fails. Returns stdout."""
    result = subprocess.run(
        list(args),
        input=stdin,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        check=False,
    )
    if result.returncode != 0:
        raise OpsError(f"{args[0]} failed:\n{result.stderr.strip()}")
    return result.stdout


def psql(sql: str, variables: Mapping[str, str] | None = None, database: str | None = None) -> str:
    """Run `sql` in one transaction; `:'name'` / `:"name"` refer to `variables`.

    Returns unaligned, tuples-only output (one row per line, columns separated by `|`).
    """
    variables = variables or {}
    script = "".join(f"\\getenv {name} PDAM_VAR_{name}\n" for name in variables) + sql
    args = ["psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "--single-transaction"]
    if database:
        args += ["--dbname", database]
    env = {f"PDAM_VAR_{name}": value for name, value in variables.items()}
    return run(args, stdin=script, env=env).strip()


def default_database() -> str:
    return os.environ["PGDATABASE"]
