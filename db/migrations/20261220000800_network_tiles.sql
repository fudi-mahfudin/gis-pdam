-- migrate:up
-- S5b: short codes for the coded values, the derived Zone of a feature, and the tile functions
-- of the Pipes, Nodes and Customers layers (docs/spec/architecture.md § Tiles and basemap).

-- Tiles carry the filter fields as short codes (prd.md § Tiles); clients read the mapping here.
ALTER TABLE network.coded_values ADD COLUMN short_code text;

UPDATE network.coded_values AS cv SET short_code = v.short_code
FROM (
    VALUES
        ('asset_status', 'Planned', 'P'),
        ('asset_status', 'In Service', 'I'),
        ('asset_status', 'Abandoned', 'A'),
        ('node_type', 'Junction', 'J'),
        ('node_type', 'Valve', 'V'),
        ('node_type', 'Hydrant', 'H'),
        ('node_type', 'Bulk Meter', 'M'),
        ('node_type', 'Pump', 'P'),
        ('node_type', 'Reservoir', 'R'),
        ('node_type', 'Source', 'S'),
        ('valve_kind', 'Gate', 'G'),
        ('valve_kind', 'Butterfly', 'B'),
        ('valve_kind', 'PRV', 'R'),
        ('valve_kind', 'Check', 'C'),
        ('valve_kind', 'Air Release', 'A'),
        ('valve_kind', 'Washout', 'W'),
        ('normal_position', 'Open', 'O'),
        ('normal_position', 'Closed', 'C'),
        ('reservoir_type', 'Ground', 'G'),
        ('reservoir_type', 'Elevated', 'E'),
        ('pipe_class', 'Transmission', 'T'),
        ('pipe_class', 'Distribution', 'D'),
        ('pipe_class', 'Service', 'S'),
        ('distribution_order', 'Primary', 'P'),
        ('distribution_order', 'Secondary', 'S'),
        ('distribution_order', 'Tertiary', 'T'),
        ('distribution_order', 'Pelayanan', 'L'),
        ('material', 'PVC', 'PVC'),
        ('material', 'HDPE', 'HDPE'),
        ('material', 'DCIP', 'DCIP'),
        ('material', 'Steel', 'STL'),
        ('material', 'GIP', 'GIP'),
        ('material', 'ACP', 'ACP'),
        ('material', 'Unknown', 'UNK'),
        ('customer_status', 'Active', 'A'),
        ('customer_status', 'Temporarily Closed', 'T'),
        ('customer_status', 'Disconnected', 'D'),
        ('meter_size', '½"', '1/2'),
        ('meter_size', '¾"', '3/4'),
        ('meter_size', '1"', '1'),
        ('meter_size', '1½"', '1-1/2'),
        ('meter_size', '2"', '2'),
        ('kelompok', 'I', 'I'),
        ('kelompok', 'II', 'II'),
        ('kelompok', 'III', 'III'),
        ('kelompok', 'Khusus', 'K')
) AS v (domain, value, short_code)
WHERE cv.domain = v.domain AND cv.value = v.value;

-- Nominal Diameter is a number in tiles, so its short code is the value itself.
UPDATE network.coded_values SET short_code = value
WHERE domain = 'nominal_diameter_mm';

ALTER TABLE network.coded_values ALTER COLUMN short_code SET NOT NULL;
ALTER TABLE network.coded_values ADD UNIQUE (domain, short_code);

COMMENT ON COLUMN network.coded_values.short_code IS
'The code a tile carries for this value (unique per domain). Styles and filters match on it.';

CREATE FUNCTION network.point_zone_id(geom public.geometry) RETURNS bigint
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    SELECT zn.id
    FROM network.zones AS zn
    WHERE st_intersects(zn.geom, point_zone_id.geom)
    ORDER BY zn.id
    LIMIT 1;
$$;

COMMENT ON FUNCTION network.point_zone_id(public.geometry) IS
'The derived Zone of a Node or Customer at `geom` (EPSG:32748): the Zone holding it, or NULL
outside every Zone (schema.md § Relationships). Raises no rule codes.';

CREATE FUNCTION network.pipe_zone_id(geom public.geometry) RETURNS bigint
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    WITH candidates AS (
        SELECT zn.id, zn.geom
        FROM network.zones AS zn
        WHERE st_intersects(zn.geom, pipe_zone_id.geom)
    )

    -- Most Pipes lie in one Zone: only measure the overlaps when there is more than one.
    SELECT c.id
    FROM candidates AS c
    ORDER BY
        CASE
            WHEN (SELECT count(*) FROM candidates) = 1 THEN 0
            ELSE st_length(st_intersection(c.geom, pipe_zone_id.geom))
        END DESC,
        c.id ASC
    LIMIT 1;
$$;

COMMENT ON FUNCTION network.pipe_zone_id(public.geometry) IS
'The derived Zone of a Pipe with geometry `geom` (EPSG:32748): the Zone holding most of its
length, or NULL outside every Zone (schema.md § Relationships). Raises no rule codes.';

-- A coded value's short code, for the tile properties.
CREATE FUNCTION network.short_code(domain text, value text) RETURNS text
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT cv.short_code
    FROM network.coded_values AS cv
    WHERE cv.domain = short_code.domain AND cv.value = short_code.value;
$$;

COMMENT ON FUNCTION network.short_code(text, text) IS
'The short code of `value` in coded domain `domain` (NULL if either is NULL or unknown).';

-- The tile functions filter on the storage CRS so the GiST index on geom is used: the tile
-- envelope (plus the buffer) is transformed once to EPSG:32748. Layers are drawn from z12, where
-- that transform is well-behaved (notes: UTM degenerates at low zoom, so Zones handle it apart).
CREATE FUNCTION network.tile_pipes(z integer, x integer, y integer) RETURNS bytea
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    WITH bounds AS (
        SELECT
            st_tileenvelope(z, x, y) AS tile,
            st_transform(st_tileenvelope(z, x, y, margin => 64.0 / 4096), 32748) AS search
        WHERE z >= 12
    ),

    features AS (
        SELECT
            p.id,
            p.version,
            network.short_code('pipe_class', p.pipe_class) AS cls,
            network.short_code('distribution_order', p.distribution_order) AS ord,
            network.short_code('material', p.material) AS mat,
            p.nominal_diameter_mm AS dn,
            p.installation_year AS year,
            network.short_code('asset_status', p.asset_status) AS st,
            network.pipe_zone_id(p.geom) AS zone,
            st_asmvtgeom(st_transform(p.geom, 3857), b.tile::box2d, 4096, 64, true) AS geom
        FROM bounds AS b
        INNER JOIN network.pipes AS p ON p.geom && b.search
        -- Zoom gating (US-06): Transmission and Primary from z12, every other Distribution
        -- Pipe from z14, Service Pipes from z15.
        WHERE
            z >= 15
            OR (z >= 14 AND p.pipe_class <> 'Service')
            OR p.pipe_class = 'Transmission'
            OR p.distribution_order = 'Primary'
    )

    SELECT coalesce(st_asmvt(f, 'pipes', 4096, 'geom', 'id'), '')
    FROM features AS f
    WHERE f.geom IS NOT NULL;
$$;

COMMENT ON FUNCTION network.tile_pipes(integer, integer, integer) IS
'Martin-compatible MVT of layer "pipes" for tile z/x/y (EPSG:3857). Transmission and
Distribution/Primary from z12, every other Distribution Pipe from z14, Service Pipes from z15;
empty below z12. Feature id = pipes.id; properties (coded values as coded_values.short_code):
version, cls (Pipe Class), ord (Distribution Order), mat (Material), dn (Nominal Diameter mm),
year (Installation Year), st (Asset Status), zone (derived Zone id). NULLs are omitted.
Raises no rule codes.';

CREATE FUNCTION network.tile_nodes(z integer, x integer, y integer) RETURNS bytea
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    WITH bounds AS (
        SELECT
            st_tileenvelope(z, x, y) AS tile,
            st_transform(st_tileenvelope(z, x, y, margin => 16.0 / 4096), 32748) AS search
        WHERE z >= 14
    ),

    features AS (
        SELECT
            n.id,
            n.version,
            network.short_code('node_type', n.node_type) AS type,
            network.short_code('asset_status', n.asset_status) AS st,
            network.point_zone_id(n.geom) AS zone,
            network.short_code('valve_kind', n.valve_kind) AS vk,
            network.short_code('normal_position', n.normal_position) AS np,
            n.operable AS op,
            st_asmvtgeom(st_transform(n.geom, 3857), b.tile::box2d, 4096, 16, true) AS geom
        FROM bounds AS b
        INNER JOIN network.nodes AS n ON n.geom && b.search
    )

    SELECT coalesce(st_asmvt(f, 'nodes', 4096, 'geom', 'id'), '')
    FROM features AS f
    WHERE f.geom IS NOT NULL;
$$;

COMMENT ON FUNCTION network.tile_nodes(integer, integer, integer) IS
'Martin-compatible MVT of layer "nodes" for tile z/x/y (EPSG:3857), every node type, from z14
(empty below). Feature id = nodes.id; properties (coded values as coded_values.short_code):
version, type (node type), st (Asset Status), zone (derived Zone id), and on Valves vk (Valve
Kind), np (Normal Position), op (Operable). NULLs are omitted. Raises no rule codes.';

CREATE FUNCTION network.tile_customers(z integer, x integer, y integer) RETURNS bytea
LANGUAGE sql
STABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    WITH bounds AS (
        SELECT
            st_tileenvelope(z, x, y) AS tile,
            st_transform(st_tileenvelope(z, x, y, margin => 16.0 / 4096), 32748) AS search
        WHERE z >= 15
    ),

    -- Never the Customer's name or address (prd.md § Tiles): they are fetched on selection.
    features AS (
        SELECT
            c.id,
            c.version,
            network.short_code('customer_status', c.customer_status) AS st,
            g.code AS gt,
            network.short_code('kelompok', g.kelompok) AS kel,
            network.short_code('meter_size', c.meter_size) AS meter,
            network.point_zone_id(c.geom) AS zone,
            st_asmvtgeom(st_transform(c.geom, 3857), b.tile::box2d, 4096, 16, true) AS geom
        FROM bounds AS b
        INNER JOIN network.customers AS c ON c.geom && b.search
        LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    )

    SELECT coalesce(st_asmvt(f, 'customers', 4096, 'geom', 'id'), '')
    FROM features AS f
    WHERE f.geom IS NOT NULL;
$$;

COMMENT ON FUNCTION network.tile_customers(integer, integer, integer) IS
'Martin-compatible MVT of layer "customers" for tile z/x/y (EPSG:3857), from z15 (empty below).
Feature id = customers.id; properties (coded values as coded_values.short_code): version,
st (Customer Status), gt (Golongan Tarif code), kel (Kelompok), meter (Meter Size), zone
(derived Zone id). Never the name or address. NULLs are omitted. Raises no rule codes.';

-- migrate:down
DROP FUNCTION network.tile_customers(integer, integer, integer);
DROP FUNCTION network.tile_nodes(integer, integer, integer);
DROP FUNCTION network.tile_pipes(integer, integer, integer);
DROP FUNCTION network.short_code(text, text);
DROP FUNCTION network.pipe_zone_id(public.geometry);
DROP FUNCTION network.point_zone_id(public.geometry);
ALTER TABLE network.coded_values DROP COLUMN short_code;
