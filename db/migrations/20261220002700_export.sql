-- migrate:up
-- S16: Export. What the header Export writes per layer (network.export_features(), on the
-- *_filtered() functions), and export_log, who exported what and when (US-29).

-- One row per export, written by api/ when the file is built. Purged after 2 years by the
-- backup service (deploy/backup/pdam_ops/backup.py, on `at`).
CREATE TABLE network.export_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('header', 'table', 'report')),
    layers text[],
    table_name text,
    format text NOT NULL CHECK (format IN ('gpkg', 'xlsx')),
    scope jsonb NOT NULL,
    filters jsonb NOT NULL DEFAULT '{}',
    row_counts jsonb NOT NULL,
    -- A header export names its layers; a dock table or report export names its table.
    CHECK ((kind = 'header') = (layers IS NOT NULL AND table_name IS NULL)),
    CHECK ((kind = 'header') <> (table_name IS NOT NULL))
);

COMMENT ON TABLE network.export_log IS
'Every export (header, dock table, report): actor, at, kind, layers (header) or table_name,
format, scope (header: {scope: whole} or {scope: extent, bbox}; a table: its request), filters
({layer: filter spec}) and row_counts ({layer or sheet: rows}). Kept 2 years (prd.md § Retention);
Admin-only and read-only in /admin/. Exports carry personal data (UU PDP 27/2022).';

CREATE INDEX export_log_at_idx ON network.export_log (at);

-- The Asset Code of a Node or Pipe, the Code of a Zone (NULL for NULL).
CREATE FUNCTION network.export_node_code(node_id bigint) RETURNS text
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT n.asset_code FROM network.nodes AS n WHERE n.id = node_id;
$$;

CREATE FUNCTION network.export_zone_code(zone_id bigint) RETURNS text
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT zn.code FROM network.zones AS zn WHERE zn.id = zone_id;
$$;

-- The node type of an export layer (valves → Valve, …); NULL for pipes, customers and zones.
CREATE FUNCTION network.export_node_type(layer text) RETURNS text
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT CASE layer
        WHEN 'valves' THEN 'Valve'
        WHEN 'junctions' THEN 'Junction'
        WHEN 'hydrants' THEN 'Hydrant'
        WHEN 'bulk_meters' THEN 'Bulk Meter'
        WHEN 'pumps' THEN 'Pump'
        WHEN 'reservoirs' THEN 'Reservoir'
        WHEN 'sources' THEN 'Source'
    END;
$$;


-- The columns of an export layer, in sheet order (export_features()' properties are jsonb).
-- Points carry lon/lat in EPSG:4326; Pipes carry length_m (ui.md § Export). Each node type has
-- only its own attributes (schema.md § Nodes).
CREATE FUNCTION network.export_columns(layer text) RETURNS text[]
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT CASE
        WHEN layer = 'pipes' THEN ARRAY[
            'id', 'asset_code', 'pipe_class', 'distribution_order', 'material',
            'nominal_diameter_mm', 'asset_status', 'installation_year', 'length_m',
            'start_node', 'end_node', 'zone', 'legacy_code', 'notes'
        ]
        WHEN layer = 'customers' THEN ARRAY[
            'id', 'nomor_sambungan', 'name', 'address', 'golongan_tarif', 'kelompok',
            'customer_status', 'connection_date', 'meter_serial', 'meter_size', 'meter_brand',
            'meter_installation_year', 'pipe', 'zone', 'legacy_code', 'notes', 'lon', 'lat'
        ]
        WHEN layer = 'zones' THEN ARRAY['id', 'code', 'name', 'supply_zone']
        WHEN network.export_node_type(layer) IS NOT NULL THEN
            ARRAY['id', 'asset_code', 'asset_status', 'installation_year']
            || CASE network.export_node_type(layer)
                WHEN 'Valve' THEN
                    ARRAY['valve_kind', 'normal_position', 'operable', 'diameter_mm']
                WHEN 'Hydrant' THEN ARRAY['diameter_mm']
                WHEN 'Bulk Meter' THEN ARRAY['diameter_mm', 'serial', 'metered_zone']
                WHEN 'Pump' THEN ARRAY['capacity_lps', 'head_m']
                WHEN 'Reservoir' THEN ARRAY['capacity_m3', 'reservoir_type']
                WHEN 'Source' THEN ARRAY['name', 'capacity_lps']
                ELSE ARRAY[]::text[]
            END
            || ARRAY['zone', 'legacy_code', 'notes', 'lon', 'lat']
    END;
$$;

COMMENT ON FUNCTION network.export_columns(text) IS
'The columns of export layer `layer` (pipes, customers, zones, or a node layer: valves,
junctions, hydrants, bulk_meters, pumps, reservoirs, sources) in sheet order: the keys of
network.export_features()'' properties. NULL for an unknown layer. Raises no rule codes.';

CREATE FUNCTION network.export_pipe(p network.pipes) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT jsonb_build_object(
        'id', p.id,
        'asset_code', p.asset_code,
        'pipe_class', p.pipe_class,
        'distribution_order', p.distribution_order,
        'material', p.material,
        'nominal_diameter_mm', p.nominal_diameter_mm,
        'asset_status', p.asset_status,
        'installation_year', p.installation_year,
        'length_m', round(p.length_m::numeric, 2),
        'start_node', network.export_node_code(p.start_node_id),
        'end_node', network.export_node_code(p.end_node_id),
        'zone', network.export_zone_code(network.pipe_zone_id(p.geom)),
        'legacy_code', p.legacy_code,
        'notes', p.notes
    );
$$;

CREATE FUNCTION network.export_node(n network.nodes) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT jsonb_build_object(
        'id', n.id,
        'asset_code', n.asset_code,
        'asset_status', n.asset_status,
        'installation_year', n.installation_year,
        'zone', network.export_zone_code(network.point_zone_id(n.geom)),
        'legacy_code', n.legacy_code,
        'notes', n.notes,
        'lon', st_x(st_transform(n.geom, 4326)),
        'lat', st_y(st_transform(n.geom, 4326))
    ) || CASE n.node_type
        WHEN 'Valve' THEN jsonb_build_object(
            'valve_kind', n.valve_kind,
            'normal_position', n.normal_position,
            'operable', n.operable,
            'diameter_mm', n.diameter_mm
        )
        WHEN 'Hydrant' THEN jsonb_build_object('diameter_mm', n.diameter_mm)
        WHEN 'Bulk Meter' THEN jsonb_build_object(
            'diameter_mm', n.diameter_mm,
            'serial', n.serial,
            'metered_zone', network.export_zone_code(n.metered_zone_id)
        )
        WHEN 'Pump' THEN jsonb_build_object('capacity_lps', n.capacity_lps, 'head_m', n.head_m)
        WHEN 'Reservoir' THEN jsonb_build_object(
            'capacity_m3', n.capacity_m3, 'reservoir_type', n.reservoir_type
        )
        WHEN 'Source' THEN jsonb_build_object('name', n.name, 'capacity_lps', n.capacity_lps)
        ELSE '{}'::jsonb
    END;
$$;

CREATE FUNCTION network.export_customer(c network.customers) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT jsonb_build_object(
        'id', c.id,
        'nomor_sambungan', c.nomor_sambungan,
        'name', c.name,
        'address', c.address,
        'golongan_tarif', g.code,
        'kelompok', g.kelompok,
        'customer_status', c.customer_status,
        'connection_date', c.connection_date,
        'meter_serial', c.meter_serial,
        'meter_size', c.meter_size,
        'meter_brand', c.meter_brand,
        'meter_installation_year', c.meter_installation_year,
        'pipe', (SELECT p.asset_code FROM network.pipes AS p WHERE p.id = c.pipe_id),
        'zone', network.export_zone_code(network.point_zone_id(c.geom)),
        'legacy_code', c.legacy_code,
        'notes', c.notes,
        'lon', st_x(st_transform(c.geom, 4326)),
        'lat', st_y(st_transform(c.geom, 4326))
    )
    FROM (SELECT) AS one
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id;
$$;

CREATE FUNCTION network.export_features(
    layer text, spec jsonb, bbox double precision[], max_features integer
) RETURNS TABLE (properties jsonb, geometry json)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    node_type text := network.export_node_type(layer);
    box geometry;
    found bigint[];
BEGIN
    IF network.export_columns(layer) IS NULL THEN
        RAISE EXCEPTION 'unknown export layer %', layer;
    END IF;
    IF bbox IS NOT NULL THEN
        box := st_transform(st_makeenvelope(bbox[1], bbox[2], bbox[3], bbox[4], 4326), 32748);
    END IF;
    -- One more than the cap, so an export over it is told apart without counting it all.
    IF layer = 'pipes' THEN
        found := ARRAY(
            SELECT f.id FROM network.pipes_filtered(spec) AS f
            WHERE box IS NULL OR st_intersects(f.geom, box)
            ORDER BY f.asset_code LIMIT max_features + 1
        );
    ELSIF layer = 'customers' THEN
        found := ARRAY(
            SELECT f.id FROM network.customers_filtered(spec) AS f
            WHERE box IS NULL OR st_intersects(f.geom, box)
            ORDER BY f.nomor_sambungan LIMIT max_features + 1
        );
    ELSIF layer = 'zones' THEN
        -- Zones have no filter fields: any field is INVALID_FILTER.
        PERFORM network.check_filter_spec(layer, spec);
        found := ARRAY(
            SELECT zn.id FROM network.zones AS zn
            WHERE box IS NULL OR st_intersects(zn.geom, box)
            ORDER BY zn.code LIMIT max_features + 1
        );
    ELSE
        found := ARRAY(
            SELECT f.id FROM network.typed_nodes_filtered(layer, node_type, spec) AS f
            WHERE box IS NULL OR st_intersects(f.geom, box)
            ORDER BY f.asset_code LIMIT max_features + 1
        );
    END IF;
    IF cardinality(found) > max_features THEN
        PERFORM network.reject(
            'EXPORT_TOO_LARGE',
            format(
                'More than %s features in %s: narrow the filters/extent or use QGIS',
                max_features, layer
            )
        );
    END IF;

    IF layer = 'pipes' THEN
        RETURN QUERY
        SELECT network.export_pipe(p), st_asgeojson(p.geom, 3)::json
        FROM unnest(found) WITH ORDINALITY AS u (id, i)
        INNER JOIN network.pipes AS p ON u.id = p.id
        ORDER BY u.i;
    ELSIF layer = 'customers' THEN
        RETURN QUERY
        SELECT network.export_customer(c), st_asgeojson(c.geom, 3)::json
        FROM unnest(found) WITH ORDINALITY AS u (id, i)
        INNER JOIN network.customers AS c ON u.id = c.id
        ORDER BY u.i;
    ELSIF layer = 'zones' THEN
        RETURN QUERY
        SELECT
            jsonb_build_object(
                'id', zn.id, 'code', zn.code, 'name', zn.name, 'supply_zone', zn.supply_zone
            ),
            st_asgeojson(zn.geom, 3)::json
        FROM unnest(found) WITH ORDINALITY AS u (id, i)
        INNER JOIN network.zones AS zn ON u.id = zn.id
        ORDER BY u.i;
    ELSE
        RETURN QUERY
        SELECT network.export_node(n), st_asgeojson(n.geom, 3)::json
        FROM unnest(found) WITH ORDINALITY AS u (id, i)
        INNER JOIN network.nodes AS n ON u.id = n.id
        ORDER BY u.i;
    END IF;
END;
$$;

COMMENT ON FUNCTION network.export_features(text, jsonb, double precision[], integer) IS
'The features of export layer `layer` (network.export_columns()) that pass filter spec `spec`
(network.<layer>_filtered(); Zones take only {}) and meet the lon/lat extent `bbox` [west, south,
east, north] (NULL: the whole network), ordered by Asset Code, Nomor Sambungan or Zone code. One
row per feature: `properties` keyed by export_columns(layer), and `geometry` as GeoJSON in
EPSG:32748 (mm precision). Raises EXPORT_TOO_LARGE when more than `max_features` match, and
INVALID_FILTER.';

-- The Moved Customers dock tab's rows for its XLSX: the fix has run, so each Customer's Pipe is
-- the one it was moved to, and its distance to it is the one the move measured.
CREATE FUNCTION network.moved_customer_rows(customer_ids bigint[]) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT coalesce(jsonb_agg(
        r.customer || jsonb_build_object('distance_m', st_distance(c.geom, p.geom))
        ORDER BY r.customer ->> 'nomor_sambungan'
    ), '[]')
    FROM jsonb_array_elements(network.customer_rows(customer_ids)) AS r (customer)
    INNER JOIN network.customers AS c ON (r.customer ->> 'id')::bigint = c.id
    INNER JOIN network.pipes AS p ON c.pipe_id = p.id;
$$;

COMMENT ON FUNCTION network.moved_customer_rows(bigint[]) IS
'The Customers `customer_ids` as network.customer_rows() plus distance_m, the distance from each
to its Pipe (after move_customers_to_nearest(): the Pipe it was moved to). Raises no rule codes.';

-- migrate:down
DROP FUNCTION network.moved_customer_rows(bigint[]);
DROP FUNCTION network.export_features(text, jsonb, double precision[], integer);
DROP FUNCTION network.export_customer(network.customers);
DROP FUNCTION network.export_node(network.nodes);
DROP FUNCTION network.export_pipe(network.pipes);
DROP FUNCTION network.export_columns(text);
DROP FUNCTION network.export_node_type(text);
DROP FUNCTION network.export_zone_code(bigint);
DROP FUNCTION network.export_node_code(bigint);
DROP TABLE network.export_log;
