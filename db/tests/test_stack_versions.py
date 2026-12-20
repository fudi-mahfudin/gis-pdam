"""The db image pins PostgreSQL, PostGIS and pgRouting (slice S1, deploy/db/Dockerfile)."""

import psycopg


def scalar(db: psycopg.Connection, sql: str) -> str:
    row = db.execute(sql).fetchone()
    assert row is not None
    return str(row[0])


def test_postgresql_is_18(db: psycopg.Connection) -> None:
    assert scalar(db, "SHOW server_version").startswith("18.")


def test_postgis_is_3_6(db: psycopg.Connection) -> None:
    assert scalar(db, "SELECT postgis_lib_version()").startswith("3.6.")


def test_pgrouting_is_4_0(db: psycopg.Connection) -> None:
    assert scalar(db, "SELECT pgr_version()").startswith("4.0.")
