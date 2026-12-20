"""The rule codes api/ maps are exactly the catalogue in schema.md § Rule codes (code review T3).

A code `db/` raises that api/ does not know is a 500, and a catalogued code api/ does not know
is a missed 422: either way the two lists drifted.
"""

import re
from pathlib import Path

from endpoints.rules import RULE_CODES

SCHEMA = Path(__file__).resolve().parents[2] / "docs" / "spec" / "schema.md"


def catalogue() -> set[str]:
    """The codes in the first column of the table under `### Rule codes`."""
    section = SCHEMA.read_text().split("### Rule codes", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `([A-Z_]+)`", section, flags=re.MULTILINE))


def test_the_mapped_rule_codes_are_the_schema_catalogue() -> None:
    assert len(catalogue()) > 20
    assert set(RULE_CODES) == catalogue()
