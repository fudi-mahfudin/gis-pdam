"""Rule 12: the DB generates Asset Codes from one sequence per type (prefix + 6 digits)."""

import re

import psycopg

from .network import add_node, add_pipe, scalar


def asset_code(db: psycopg.Connection, table: str, feature_id: int) -> str:
    if table == "nodes":
        return str(scalar(db, "SELECT asset_code FROM network.nodes WHERE id = %s", (feature_id,)))
    return str(scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (feature_id,)))


def number(code: str) -> int:
    return int(code.split("-")[1])


def test_pipes_get_consecutive_pip_codes(db: psycopg.Connection) -> None:
    a, b = add_node(db, "Junction", 0, 0), add_node(db, "Junction", 100, 0)
    first = asset_code(db, "pipes", add_pipe(db, a, b, (0, 0), (100, 0)))
    second = asset_code(db, "pipes", add_pipe(db, a, b, (0, 0), (50, 20), (100, 0)))

    assert re.fullmatch(r"PIP-\d{6}", first)
    assert number(second) == number(first) + 1


def test_each_node_type_has_its_own_prefix_and_sequence(db: psycopg.Connection) -> None:
    first = asset_code(db, "nodes", add_node(db, "Junction", 0, 0))
    others = [
        asset_code(db, "nodes", add_node(db, node_type, 10, 0, **attrs))
        for node_type, attrs in [
            ("Valve", {}),
            ("Hydrant", {}),
            ("Bulk Meter", {}),
            ("Pump", {}),
            ("Reservoir", {}),
            ("Source", {"name": "IPA Sitanala"}),
        ]
    ]
    second = asset_code(db, "nodes", add_node(db, "Junction", 20, 0))

    assert re.fullmatch(r"JCT-\d{6}", first)
    assert [code[:4] for code in others] == ["VLV-", "HYD-", "BMT-", "PMP-", "RSV-", "SRC-"]
    assert all(re.fullmatch(r"[A-Z]{3}-\d{6}", code) for code in others)
    assert number(second) == number(first) + 1
