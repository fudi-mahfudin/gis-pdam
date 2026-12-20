"""[ops] checks against a running stack, driven through the justfile as an operator would.

`just test-e2e` runs them on the end-to-end stack: PDAM_PROJECT and PDAM_ENV_FILE point the
recipes at it, and BACKUP_DIR is that stack's backup directory on the host.
"""

import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Stack:
    compose: list[str]
    backup_dir: Path
    database: str

    def just(
        self, *args: str, env: dict[str, str] | None = None, stdin: str = ""
    ) -> subprocess.CompletedProcess[str]:
        """Run a recipe from the repo root; the result is returned whatever its exit status."""
        return subprocess.run(
            ["just", *args],
            cwd=ROOT,
            input=stdin,
            capture_output=True,
            text=True,
            env={**os.environ, **(env or {})},
            check=False,
        )

    def compose_run(self, *args: str, stdin: str | None = None) -> str:
        result = subprocess.run(
            [*self.compose, *args],
            cwd=ROOT,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def sql(self, query: str, database: str | None = None) -> str:
        """Run `query` as the superuser inside the db container; unaligned, tuples only."""
        return self.compose_run(
            "exec", "-T", "db", "psql", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1",
            "-U", "pdam", "-d", database or self.database,
            stdin=query,
        )  # fmt: skip

    def exists(self, regclass_or_role: str) -> bool:
        return self.sql(f"SELECT {regclass_or_role} IS NOT NULL") == "t"


def evaluate_compose(env: dict[str, str] | None = None) -> list[str]:
    result = subprocess.run(
        ["just", "--evaluate", "compose"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        check=True,
    )
    return shlex.split(result.stdout)


@pytest.fixture(scope="session")
def stack() -> Stack:
    return Stack(
        compose=evaluate_compose(),
        backup_dir=Path(os.environ["BACKUP_DIR"]),
        database="pdam",
    )
