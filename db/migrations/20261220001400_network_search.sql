-- migrate:up
-- S13: one search box over the 7 search keys (ui.md § Search, US-23).

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Trigram indexes serve ILIKE '%…%' on every search key. Zones are too few to need one.
CREATE INDEX customers_nomor_sambungan_trgm_idx
ON network.customers USING gin (nomor_sambungan public.gin_trgm_ops);
CREATE INDEX customers_legacy_code_trgm_idx
ON network.customers USING gin (legacy_code public.gin_trgm_ops);
CREATE INDEX customers_meter_serial_trgm_idx
ON network.customers USING gin (meter_serial public.gin_trgm_ops);
CREATE INDEX customers_name_trgm_idx
ON network.customers USING gin (name public.gin_trgm_ops);
CREATE INDEX customers_address_trgm_idx
ON network.customers USING gin (address public.gin_trgm_ops);
CREATE INDEX pipes_asset_code_trgm_idx
ON network.pipes USING gin (asset_code public.gin_trgm_ops);
CREATE INDEX pipes_legacy_code_trgm_idx
ON network.pipes USING gin (legacy_code public.gin_trgm_ops);
CREATE INDEX nodes_asset_code_trgm_idx
ON network.nodes USING gin (asset_code public.gin_trgm_ops);
CREATE INDEX nodes_legacy_code_trgm_idx
ON network.nodes USING gin (legacy_code public.gin_trgm_ops);

CREATE FUNCTION network.search(q text, result_limit integer)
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

COMMENT ON FUNCTION network.search(text, integer) IS
'Search (ui.md § Search): up to `result_limit` Customers, Pipes, Nodes and Zones whose search
key contains `q` (trimmed; case-insensitive; % and _ are literal). Keys: Nomor Sambungan,
Legacy Code, Meter Serial, Customer name and address; Asset Code and Legacy Code of Pipes and
Nodes; Zone code and name. Customers of every Customer Status are found. Rows: layer
(customers/pipes/nodes/zones), id, code (Nomor Sambungan, Asset Code or Zone code), label
(Customer name, Pipe Class, node type or Zone name), matched (the best key) and matched_value,
bbox [west, south, east, north] in EPSG:4326. Order: a whole-value match first, then a prefix,
then a substring; within each, Zones, Nodes, Pipes, Customers, then by code. An empty `q` or a
`result_limit` below 1 returns no rows. Raises no rule codes.';

-- migrate:down
DROP FUNCTION network.search(text, integer);
DROP INDEX network.nodes_legacy_code_trgm_idx;
DROP INDEX network.nodes_asset_code_trgm_idx;
DROP INDEX network.pipes_legacy_code_trgm_idx;
DROP INDEX network.pipes_asset_code_trgm_idx;
DROP INDEX network.customers_address_trgm_idx;
DROP INDEX network.customers_name_trgm_idx;
DROP INDEX network.customers_meter_serial_trgm_idx;
DROP INDEX network.customers_legacy_code_trgm_idx;
DROP INDEX network.customers_nomor_sambungan_trgm_idx;
DROP EXTENSION pg_trgm;
