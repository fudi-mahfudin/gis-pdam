-- migrate:up
-- S17: Search-as-you-type at city scale. The same search, but each search key and match class
-- reads at most `result_limit` rows instead of ranking every match (see the function body).
-- Behaviour is unchanged: db/tests/test_search.py, and test_search_karawaci.py, which compares
-- it with the S13 query on Karawaci.

-- The whole-value class: a trigram index cannot serve an equality whose trigrams most rows
-- share ("TNG" is in every city Nomor Sambungan), so each key gets a lower() index.
CREATE INDEX customers_nomor_sambungan_lower_idx ON network.customers (lower(nomor_sambungan));
CREATE INDEX customers_legacy_code_lower_idx ON network.customers (lower(legacy_code));
CREATE INDEX customers_meter_serial_lower_idx ON network.customers (lower(meter_serial));
CREATE INDEX customers_name_lower_idx ON network.customers (lower(name));
CREATE INDEX customers_address_lower_idx ON network.customers (lower(address));
CREATE INDEX pipes_asset_code_lower_idx ON network.pipes (lower(asset_code));
CREATE INDEX pipes_legacy_code_lower_idx ON network.pipes (lower(legacy_code));
CREATE INDEX nodes_asset_code_lower_idx ON network.nodes (lower(asset_code));
CREATE INDEX nodes_legacy_code_lower_idx ON network.nodes (lower(legacy_code));

CREATE OR REPLACE FUNCTION network.search(q text, result_limit integer)
RETURNS TABLE (
    layer text,
    id bigint,
    code text,
    label text,
    matched text,
    matched_value text,
    bbox double precision[]
)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    term text := btrim(q);
    escaped text := replace(replace(replace(btrim(q), '\', '\\'), '%', '\%'), '_', '\_');
    branches text;
BEGIN
    IF term = '' OR result_limit < 1 THEN
        RETURN;
    END IF;
    -- One query per search key and match class: the whole value (case-insensitive, served
    -- by the lower() indexes above), a prefix ($2) and a substring ($3), each giving only
    -- its first `result_limit` rows by code. That is
    -- exact: the result is ordered by (rank, layer, code), so a feature that a class cut off
    -- has `result_limit` features of its layer before it. At city scale a short term
    -- ("TNG", "Jal") matches most Customers, and ranking every match took ~1 s; now each
    -- class reads at most `result_limit` rows (walking the code index when matches are
    -- dense, the trigram index when they are few). EXECUTE plans with the actual pattern.
    SELECT string_agg(
        format(
            '(SELECT %L AS layer, t.id, %L AS key, t.%I AS value, t.%I AS code'
            ' FROM network.%I AS t WHERE ' || m.test || ' ORDER BY t.%I LIMIT $4)',
            b.layer, b.key, b.col, b.code_col, b.tbl, b.col, b.code_col
        ),
        ' UNION ALL '
        ORDER BY b.ord, m.class
    ) INTO branches
    FROM (
        VALUES
        (1, 'customers', 'customers', 'nomor_sambungan', 'nomor_sambungan', 'nomor_sambungan'),
        (2, 'customers', 'customers', 'legacy_code', 'legacy_code', 'nomor_sambungan'),
        (3, 'customers', 'customers', 'meter_serial', 'meter_serial', 'nomor_sambungan'),
        (4, 'customers', 'customers', 'name', 'name', 'nomor_sambungan'),
        (5, 'customers', 'customers', 'address', 'address', 'nomor_sambungan'),
        (6, 'pipes', 'pipes', 'asset_code', 'asset_code', 'asset_code'),
        (7, 'pipes', 'pipes', 'legacy_code', 'legacy_code', 'asset_code'),
        (8, 'nodes', 'nodes', 'asset_code', 'asset_code', 'asset_code'),
        (9, 'nodes', 'nodes', 'legacy_code', 'legacy_code', 'asset_code'),
        (10, 'zones', 'zones', 'zone_code', 'code', 'code'),
        (11, 'zones', 'zones', 'zone_name', 'name', 'code')
    ) AS b (ord, layer, tbl, key, col, code_col)
    CROSS JOIN (
        VALUES (1, 'lower(t.%I) = lower($5)'), (2, 't.%I ILIKE $2'), (3, 't.%I ILIKE $3')
    ) AS m (class, test);

    RETURN QUERY EXECUTE format(
        $query$
        WITH matches AS (%s),

        -- A feature keeps its best key: the best rank, then the first key by name.
        ranked AS (
            SELECT DISTINCT ON (m.layer, m.id)
                m.layer,
                m.id,
                m.key,
                m.value,
                m.code,
                CASE
                    WHEN lower(m.value) = lower($5) THEN 0
                    WHEN m.value ILIKE $2 THEN 1
                    ELSE 2
                END AS rank,
                array_position(ARRAY['zones', 'nodes', 'pipes', 'customers'], m.layer)
                    AS layer_order
            FROM matches AS m
            ORDER BY m.layer, m.id, rank, m.key
        ),

        best AS (
            SELECT r.*
            FROM ranked AS r
            ORDER BY r.rank, r.layer_order, r.code
            LIMIT $4
        ),

        features AS (
            SELECT b.*, f.label, f.geom
            FROM best AS b
            CROSS JOIN LATERAL (
                SELECT c.name AS label, c.geom::geometry AS geom
                FROM network.customers AS c WHERE b.layer = 'customers' AND c.id = b.id
                UNION ALL
                SELECT p.pipe_class, p.geom
                FROM network.pipes AS p WHERE b.layer = 'pipes' AND p.id = b.id
                UNION ALL
                SELECT n.node_type, n.geom
                FROM network.nodes AS n WHERE b.layer = 'nodes' AND n.id = b.id
                UNION ALL
                SELECT zn.name, zn.geom
                FROM network.zones AS zn WHERE b.layer = 'zones' AND zn.id = b.id
            ) AS f
        )

        SELECT
            f.layer,
            f.id,
            f.code,
            f.label,
            f.key,
            f.value,
            ARRAY[st_xmin(e.box), st_ymin(e.box), st_xmax(e.box), st_ymax(e.box)]
        FROM features AS f
        CROSS JOIN LATERAL (SELECT st_transform(f.geom, 4326)::box2d AS box) AS e
        ORDER BY f.rank, f.layer_order, f.code
        $query$,
        branches
    ) USING NULL::text, escaped || '%', '%' || escaped || '%', result_limit, term;
END;
$$;

-- migrate:down
DROP INDEX network.nodes_legacy_code_lower_idx;
DROP INDEX network.nodes_asset_code_lower_idx;
DROP INDEX network.pipes_legacy_code_lower_idx;
DROP INDEX network.pipes_asset_code_lower_idx;
DROP INDEX network.customers_address_lower_idx;
DROP INDEX network.customers_name_lower_idx;
DROP INDEX network.customers_meter_serial_lower_idx;
DROP INDEX network.customers_legacy_code_lower_idx;
DROP INDEX network.customers_nomor_sambungan_lower_idx;
CREATE OR REPLACE FUNCTION network.search(q text, result_limit integer)
RETURNS TABLE (
    layer text,
    id bigint,
    code text,
    label text,
    matched text,
    matched_value text,
    bbox double precision[]
)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    term text := btrim(q);
    escaped text := replace(replace(replace(btrim(q), '\', '\\'), '%', '\%'), '_', '\_');
    pattern text := '%' || escaped || '%';
    prefix text := escaped || '%';
BEGIN
    IF term = '' OR result_limit < 1 THEN
        RETURN;
    END IF;
    -- One row per matching (feature, key), each from its own trigram index scan; a feature
    -- then keeps its best key.
    RETURN QUERY
    WITH matches AS (
        SELECT 'customers' AS layer, c.id, 'nomor_sambungan' AS key, c.nomor_sambungan AS value
        FROM network.customers AS c WHERE c.nomor_sambungan ILIKE pattern
        UNION ALL
        SELECT 'customers', c.id, 'legacy_code', c.legacy_code
        FROM network.customers AS c WHERE c.legacy_code ILIKE pattern
        UNION ALL
        SELECT 'customers', c.id, 'meter_serial', c.meter_serial
        FROM network.customers AS c WHERE c.meter_serial ILIKE pattern
        UNION ALL
        SELECT 'customers', c.id, 'name', c.name
        FROM network.customers AS c WHERE c.name ILIKE pattern
        UNION ALL
        SELECT 'customers', c.id, 'address', c.address
        FROM network.customers AS c WHERE c.address ILIKE pattern
        UNION ALL
        SELECT 'pipes', p.id, 'asset_code', p.asset_code
        FROM network.pipes AS p WHERE p.asset_code ILIKE pattern
        UNION ALL
        SELECT 'pipes', p.id, 'legacy_code', p.legacy_code
        FROM network.pipes AS p WHERE p.legacy_code ILIKE pattern
        UNION ALL
        SELECT 'nodes', n.id, 'asset_code', n.asset_code
        FROM network.nodes AS n WHERE n.asset_code ILIKE pattern
        UNION ALL
        SELECT 'nodes', n.id, 'legacy_code', n.legacy_code
        FROM network.nodes AS n WHERE n.legacy_code ILIKE pattern
        UNION ALL
        SELECT 'zones', zn.id, 'zone_code', zn.code
        FROM network.zones AS zn WHERE zn.code ILIKE pattern
        UNION ALL
        SELECT 'zones', zn.id, 'zone_name', zn.name
        FROM network.zones AS zn WHERE zn.name ILIKE pattern
    ),

    ranked AS (
        SELECT DISTINCT ON (m.layer, m.id)
            m.layer,
            m.id,
            m.key,
            m.value,
            CASE
                WHEN lower(m.value) = lower(term) THEN 0
                WHEN m.value ILIKE prefix THEN 1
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
        LIMIT result_limit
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
    ORDER BY b.rank, b.layer_order, b.code;
END;
$$;
