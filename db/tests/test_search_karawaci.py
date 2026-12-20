"""On Karawaci, network.search() gives what the S13 query gave (S17 made it read at most
`result_limit` rows per search key and match class; the answer must not change)."""

import psycopg
import pytest

# The S13 body of network.search() (migration 20261220001400), the reference.
S13_SEARCH = """
WITH matches AS (
    SELECT 'customers' AS layer, c.id, 'nomor_sambungan' AS key, c.nomor_sambungan AS value
    FROM network.customers AS c WHERE c.nomor_sambungan ILIKE %(pattern)s
    UNION ALL
    SELECT 'customers', c.id, 'legacy_code', c.legacy_code
    FROM network.customers AS c WHERE c.legacy_code ILIKE %(pattern)s
    UNION ALL
    SELECT 'customers', c.id, 'meter_serial', c.meter_serial
    FROM network.customers AS c WHERE c.meter_serial ILIKE %(pattern)s
    UNION ALL
    SELECT 'customers', c.id, 'name', c.name
    FROM network.customers AS c WHERE c.name ILIKE %(pattern)s
    UNION ALL
    SELECT 'customers', c.id, 'address', c.address
    FROM network.customers AS c WHERE c.address ILIKE %(pattern)s
    UNION ALL
    SELECT 'pipes', p.id, 'asset_code', p.asset_code
    FROM network.pipes AS p WHERE p.asset_code ILIKE %(pattern)s
    UNION ALL
    SELECT 'pipes', p.id, 'legacy_code', p.legacy_code
    FROM network.pipes AS p WHERE p.legacy_code ILIKE %(pattern)s
    UNION ALL
    SELECT 'nodes', n.id, 'asset_code', n.asset_code
    FROM network.nodes AS n WHERE n.asset_code ILIKE %(pattern)s
    UNION ALL
    SELECT 'nodes', n.id, 'legacy_code', n.legacy_code
    FROM network.nodes AS n WHERE n.legacy_code ILIKE %(pattern)s
    UNION ALL
    SELECT 'zones', zn.id, 'zone_code', zn.code
    FROM network.zones AS zn WHERE zn.code ILIKE %(pattern)s
    UNION ALL
    SELECT 'zones', zn.id, 'zone_name', zn.name
    FROM network.zones AS zn WHERE zn.name ILIKE %(pattern)s
),

ranked AS (
    SELECT DISTINCT ON (m.layer, m.id)
        m.layer,
        m.id,
        m.key,
        m.value,
        CASE
            WHEN lower(m.value) = lower(%(term)s) THEN 0
            WHEN m.value ILIKE %(prefix)s THEN 1
            ELSE 2
        END AS rank,
        array_position(ARRAY['zones', 'nodes', 'pipes', 'customers'], m.layer) AS layer_order
    FROM matches AS m
    ORDER BY m.layer, m.id, rank, m.key
),

features AS (
    SELECT r.*, f.code, f.label, f.geom
    FROM ranked AS r
    CROSS JOIN LATERAL (
        SELECT c.nomor_sambungan AS code, c.name AS label, c.geom::geometry AS geom
        FROM network.customers AS c WHERE r.layer = 'customers' AND c.id = r.id
        UNION ALL
        SELECT p.asset_code, p.pipe_class, p.geom
        FROM network.pipes AS p WHERE r.layer = 'pipes' AND p.id = r.id
        UNION ALL
        SELECT n.asset_code, n.node_type, n.geom
        FROM network.nodes AS n WHERE r.layer = 'nodes' AND n.id = r.id
        UNION ALL
        SELECT zn.code, zn.name, zn.geom
        FROM network.zones AS zn WHERE r.layer = 'zones' AND zn.id = r.id
    ) AS f
),

best AS (
    SELECT f.*
    FROM features AS f
    ORDER BY f.rank, f.layer_order, f.code
    LIMIT %(limit)s
)

SELECT
    b.layer,
    b.id,
    b.code,
    b.label,
    b.key,
    b.value,
    ARRAY[st_xmin(e.box), st_ymin(e.box), st_xmax(e.box), st_ymax(e.box)]
FROM best AS b
CROSS JOIN LATERAL (SELECT st_transform(b.geom, 4326)::box2d AS box) AS e
ORDER BY b.rank, b.layer_order, b.code
"""
TERMS = [
    "KRW-03-000123",
    "KRW",
    "KRW-0",
    "VLV",
    "VLV-0001",
    "PIP-00020",
    "AM8",
    "Santoso",
    "Jal",
    "Jalan Anggrek",
    "Gang Mede",
    "Cim",
    "Cimone",
    "ZN-05",
    "ZN-1",
    "ari",
    "gg.",
    "100%",
]


def s13(db: psycopg.Connection, term: str, limit: int) -> list[tuple[object, ...]]:
    t = term.strip()
    escaped = t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    args = {"term": t, "pattern": f"%{escaped}%", "prefix": f"{escaped}%", "limit": limit}
    return db.execute(S13_SEARCH, args).fetchall()


@pytest.mark.parametrize("limit", [10, 500])
@pytest.mark.parametrize("term", TERMS)
def test_search_gives_the_s13_rows_in_the_s13_order(
    karawaci: psycopg.Connection, term: str, limit: int
) -> None:
    got = karawaci.execute("SELECT * FROM network.search(%s, %s)", [term, limit]).fetchall()

    assert got == s13(karawaci, term, limit)
