"""The Load: staging → network.load_from_staging() in one transaction (dummy-data.md § Load)."""

from collections.abc import Callable

import psycopg
import pytest

from .network import add_node, add_pipe, scalar
from .staging import (
    load,
    rejected_load,
    stage,
    stage_customer,
    stage_dataset,
    stage_node,
    stage_pipe,
)


def test_load_inserts_every_layer_and_returns_the_counts(db: psycopg.Connection) -> None:
    stage_dataset(db)

    counts = load(db)

    assert counts == {
        "golongan_tarif": 15,
        "zones": 1,
        "nodes": 3,
        "pipes": 2,
        "customers": 1,
    }


def test_load_is_one_audit_event_and_every_feature_starts_at_version_1(
    db: psycopg.Connection,
) -> None:
    stage_dataset(db)

    load(db)

    assert db.execute("SELECT operation, source FROM network.audit_tx").fetchall() == [
        ("load", "test.gpkg sha256:abc")
    ]
    assert scalar(db, "SELECT count(*) FROM network.audit_log") == 0
    versions = """
        SELECT array_agg(DISTINCT version) FROM (
            SELECT version FROM network.zones UNION ALL SELECT version FROM network.nodes
            UNION ALL SELECT version FROM network.pipes
            UNION ALL SELECT version FROM network.customers
        ) AS v
    """
    assert scalar(db, versions) == [1]


def network_rows(db: psycopg.Connection) -> int:
    return int(
        scalar(
            db,
            "SELECT (SELECT count(*) FROM network.zones) + (SELECT count(*) FROM network.nodes)"
            " + (SELECT count(*) FROM network.pipes) + (SELECT count(*) FROM network.customers)",
        )
    )


@pytest.mark.parametrize(
    ("table", "stage_bad_row"),
    [
        ("nodes", lambda db: stage_node(db, "ABC-12", "Junction", 300)),
        # A valid code of another type is still wrong for a Pipe.
        ("pipes", lambda db: stage_pipe(db, "JCT-000009", "JCT-000002", None, 200, 300)),
    ],
)
def test_a_malformed_asset_code_aborts_the_whole_load_naming_the_row(
    db: psycopg.Connection, table: str, stage_bad_row: Callable[[psycopg.Connection], int]
) -> None:
    stage_dataset(db)
    stage_node(db, None, "Junction", 300)
    fid = stage_bad_row(db)

    message = rejected_load(db, "INVALID_ASSET_CODE")

    assert f"staging.{table} fid {fid}" in message
    assert network_rows(db) == 0


@pytest.mark.parametrize("nomor", [None, "", "  "])
def test_a_missing_nomor_sambungan_aborts_the_load_naming_the_row(
    db: psycopg.Connection, nomor: str | None
) -> None:
    stage_dataset(db)
    fid = stage_customer(db, nomor)

    message = rejected_load(db, "NOMOR_SAMBUNGAN_MISSING")

    assert f"staging.customers fid {fid}" in message
    assert network_rows(db) == 0


def test_a_duplicate_nomor_sambungan_aborts_the_load_naming_the_second_row(
    db: psycopg.Connection,
) -> None:
    stage_dataset(db)
    fid = stage_customer(db, "KRW-01-000001")

    message = rejected_load(db, "NOMOR_SAMBUNGAN_TAKEN")

    assert f"staging.customers fid {fid} (KRW-01-000001)" in message
    assert network_rows(db) == 0


@pytest.mark.parametrize(
    ("table", "stage_repeat"),
    [
        ("nodes", lambda db: stage_node(db, "JCT-000002", "Junction", 400)),
        ("pipes", lambda db: stage_pipe(db, "PIP-000001", "JCT-000002", None, 200, 300)),
    ],
)
def test_a_repeated_asset_code_aborts_the_load_naming_the_second_row(
    db: psycopg.Connection, table: str, stage_repeat: Callable[[psycopg.Connection], int]
) -> None:
    stage_dataset(db)
    stage_node(db, None, "Junction", 300)
    fid = stage_repeat(db)

    message = rejected_load(db, "ASSET_CODE_TAKEN")

    assert f"staging.{table} fid {fid}" in message
    assert network_rows(db) == 0


def test_after_a_load_new_features_get_the_codes_after_the_highest_loaded(
    db: psycopg.Connection,
) -> None:
    # Sequences are not rolled back with the test, so load codes above any used before.
    top = 1000 + int(
        scalar(
            db,
            "SELECT greatest(coalesce(pg_sequence_last_value('network.asset_code_jct_seq'), 0),"
            " coalesce(pg_sequence_last_value('network.asset_code_pip_seq'), 0))",
        )
    )
    stage_dataset(db)
    stage_node(db, f"JCT-{top:06d}", "Junction", 300)
    stage_pipe(db, f"PIP-{top:06d}", "JCT-000002", f"JCT-{top:06d}", 200, 300)
    load(db)

    a = add_node(db, "Junction", 0, 50)
    pipe = add_pipe(db, a, None, (0, 50), (0, 0))

    node_code = scalar(db, "SELECT asset_code FROM network.nodes WHERE id = %s", (a,))
    assert node_code == f"JCT-{top + 1:06d}"
    pipe_code = scalar(db, "SELECT asset_code FROM network.pipes WHERE id = %s", (pipe,))
    assert pipe_code == f"PIP-{top + 1:06d}"


def test_empty_asset_codes_are_generated_past_the_loaded_ones(db: psycopg.Connection) -> None:
    stage_dataset(db)
    stage_node(db, None, "Junction", 300)
    stage_node(db, "JCT-090000", "Junction", 400)
    stage_pipe(db, None, "JCT-000002", None, 200, 300)
    # --replace: the sequences restart from the loaded codes alone.
    load(db, replace=True)

    codes = db.execute(
        "SELECT asset_code FROM network.nodes WHERE st_x(geom) = %s"
        " UNION ALL SELECT asset_code FROM network.pipes WHERE end_node_id = ("
        "  SELECT id FROM network.nodes WHERE st_x(geom) = %s)",
        (676300.0, 676300.0),
    ).fetchall()
    assert codes == [("JCT-090001",), ("PIP-000003",)]


def test_a_load_into_a_network_with_data_is_refused(
    db: psycopg.Connection, fixture_zones: None
) -> None:
    stage_dataset(db)

    rejected_load(db, "NETWORK_NOT_EMPTY")

    assert scalar(db, "SELECT array_agg(code ORDER BY code) FROM network.zones") == [
        "ZN-01",
        "ZN-02",
    ]


def test_a_replace_load_replaces_the_network_and_its_edit_history(
    db: psycopg.Connection, fixture_network: None
) -> None:
    stage_dataset(db)

    counts = load(db, replace=True)

    assert counts["zones"] == 1
    assert counts["customers"] == 1
    assert scalar(db, "SELECT array_agg(operation) FROM network.audit_tx") == ["load"]
    assert scalar(db, "SELECT count(*) FROM network.audit_log") == 0


def test_a_load_of_more_customers_than_the_lock_table_holds_commits_in_one_transaction(
    db: psycopg.Connection,
) -> None:
    # One lock per row would overflow the shared lock table (at ~15k rows) at the default
    # max_locks_per_transaction (64 x 100 connections): "out of shared memory".
    stage_dataset(db)
    db.execute(
        "INSERT INTO staging.customers (nomor_sambungan, customer_status, pipe, geom)"
        " SELECT format('KRW-01-%s', lpad(n::text, 6, '0')), 'Active', 'PIP-000002',"
        "  st_setsrid(st_makepoint(676150, 9316010), 32748)"
        " FROM generate_series(2, 30001) AS n"
    )

    assert load(db)["customers"] == 30_001


@pytest.mark.parametrize(
    ("rule", "table", "stage_bad_row"),
    [
        (
            "ENDPOINT_WITHOUT_NODE",
            "pipes",
            lambda db: stage_pipe(db, "PIP-000003", "JCT-000002", "JCT-000404", 200, 300),
        ),
        (
            "INVALID_VALUE",
            "nodes",
            lambda db: stage_node(db, "BMT-000001", "Bulk Meter", 300, metered_zone="ZN-99"),
        ),
        ("INVALID_VALUE", "customers", lambda db: stage_customer(db, "K-2", golongan_tarif="X9")),
        ("CUSTOMER_PIPE_CLASS", "customers", lambda db: stage_customer(db, "K-2", "PIP-000404")),
        ("CUSTOMER_PIPE_CLASS", "customers", lambda db: stage_customer(db, "K-2", None)),
        # A trigger's own rule: a third Pipe on the Valve.
        (
            "NODE_DEGREE",
            "pipes",
            lambda db: stage_pipe(db, "PIP-000003", "VLV-000001", None, 100, 300),
        ),
    ],
)
def test_a_row_breaking_a_rule_or_a_reference_aborts_the_load_naming_it(
    db: psycopg.Connection,
    rule: str,
    table: str,
    stage_bad_row: Callable[[psycopg.Connection], int],
) -> None:
    stage_dataset(db)
    stage_node(db, None, "Junction", 300)
    fid = stage_bad_row(db)

    message = rejected_load(db, rule)

    assert f"staging.{table} fid {fid}" in message
    assert network_rows(db) == 0


def test_only_the_loader_role_may_load(db: psycopg.Connection) -> None:
    db.execute("SET LOCAL ROLE network_editor")

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("SELECT network.load_from_staging('x', false)")


def test_the_file_lookup_replaces_the_golongan_tarif_list(db: psycopg.Connection) -> None:
    stage_dataset(db)
    stage(db, "golongan_tarif", code="R2", name="Rumah Tangga 2", kelompok="II")

    assert load(db)["golongan_tarif"] == 1
