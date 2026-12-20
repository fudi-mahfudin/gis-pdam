"""Size budget for Python: at most 300 lines per file (CODING_STANDARDS.md § Lint).

Usage: check_file_length.py DIR... Migrations and fixtures are exempt.
"""

import sys
from pathlib import Path

MAX_LINES = 300
EXEMPT_PARTS = {"migrations", "fixtures", ".venv", "node_modules"}


def too_long(roots: list[Path]) -> list[tuple[Path, int]]:
    found = []
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if EXEMPT_PARTS.intersection(path.parts):
                continue
            lines = len(path.read_text(encoding="utf-8").splitlines())
            if lines > MAX_LINES:
                found.append((path, lines))
    return found


def main() -> int:
    violations = too_long([Path(arg) for arg in sys.argv[1:]])
    for path, lines in violations:
        print(f"{path}: {lines} lines (max {MAX_LINES})")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
