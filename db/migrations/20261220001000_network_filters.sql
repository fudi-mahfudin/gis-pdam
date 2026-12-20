-- migrate:up
-- S14: filter specs. The fixed filter fields per layer (docs/spec/ui.md § Filters) and
-- network.<layer>_filtered(spec), the only place a filter spec becomes SQL.

-- One row per filter field of a layer. `property` is the tile property the field matches on
-- (tile_<layer> COMMENT ON FUNCTION); `domain` is the coded-value domain of its options.
CREATE TABLE network.filter_fields (
    layer text NOT NULL,
    field text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('values', 'range')),
    property text NOT NULL,
    domain text,
    sort_order integer NOT NULL,
    PRIMARY KEY (layer, field)
);

COMMENT ON TABLE network.filter_fields IS
'The fixed filter fields per layer (ui.md § Filters): `values` fields take a list of values
(OR), `range` fields take {min, max} (inclusive). Read-only; changed only by migration.';

INSERT INTO network.filter_fields (layer, field, kind, property, domain, sort_order)
VALUES
    ('pipes', 'pipe_class', 'values', 'cls', 'pipe_class', 1),
    ('pipes', 'distribution_order', 'values', 'ord', 'distribution_order', 2),
    ('pipes', 'material', 'values', 'mat', 'material', 3),
    ('pipes', 'nominal_diameter', 'range', 'dn', NULL, 4),
    ('pipes', 'installation_year', 'range', 'year', NULL, 5),
    ('pipes', 'asset_status', 'values', 'st', 'asset_status', 6),
    ('pipes', 'zone', 'values', 'zone', NULL, 7),
    ('valves', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('valves', 'zone', 'values', 'zone', NULL, 2),
    ('valves', 'valve_kind', 'values', 'vk', 'valve_kind', 3),
    ('valves', 'normal_position', 'values', 'np', 'normal_position', 4),
    ('valves', 'operable', 'values', 'op', NULL, 5),
    ('junctions', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('junctions', 'zone', 'values', 'zone', NULL, 2),
    ('hydrants', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('hydrants', 'zone', 'values', 'zone', NULL, 2),
    ('bulk_meters', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('bulk_meters', 'zone', 'values', 'zone', NULL, 2),
    ('pumps', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('pumps', 'zone', 'values', 'zone', NULL, 2),
    ('reservoirs', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('reservoirs', 'zone', 'values', 'zone', NULL, 2),
    ('sources', 'asset_status', 'values', 'st', 'asset_status', 1),
    ('sources', 'zone', 'values', 'zone', NULL, 2),
    ('customers', 'customer_status', 'values', 'st', 'customer_status', 1),
    ('customers', 'golongan_tarif', 'values', 'gt', NULL, 2),
    ('customers', 'kelompok', 'values', 'kel', 'kelompok', 3),
    ('customers', 'meter_size', 'values', 'meter', 'meter_size', 4),
    ('customers', 'zone', 'values', 'zone', NULL, 5);

-- Rejects a spec that is not an object of known fields, each a list or an inclusive range.
CREATE FUNCTION network.check_filter_spec(layer text, spec jsonb) RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
DECLARE
    entry record;
    field_kind text;
BEGIN
    IF spec IS NULL OR jsonb_typeof(spec) <> 'object' THEN
        PERFORM network.reject('INVALID_FILTER', 'A filter spec is a JSON object');
    END IF;
    FOR entry IN SELECT e.key, e.value FROM jsonb_each(spec) AS e LOOP
        SELECT ff.kind INTO field_kind
        FROM network.filter_fields AS ff
        WHERE ff.layer = check_filter_spec.layer AND ff.field = entry.key;
        IF field_kind IS NULL THEN
            PERFORM network.reject(
                'INVALID_FILTER', format('%s has no filter field %L', layer, entry.key)
            );
        ELSIF field_kind = 'values' AND jsonb_typeof(entry.value) <> 'array' THEN
            PERFORM network.reject(
                'INVALID_FILTER', format('Filter field %L takes a list of values', entry.key)
            );
        ELSIF field_kind = 'range' AND NOT (
            jsonb_typeof(entry.value) = 'object'
            AND entry.value - 'min' - 'max' = '{}'::jsonb
            AND coalesce(jsonb_typeof(entry.value -> 'min'), 'number') = 'number'
            AND coalesce(jsonb_typeof(entry.value -> 'max'), 'number') = 'number'
        ) THEN
            PERFORM network.reject(
                'INVALID_FILTER', format('Filter field %L takes {min, max} numbers', entry.key)
            );
        END IF;
    END LOOP;
END;
$$;

COMMENT ON FUNCTION network.check_filter_spec(text, jsonb) IS
'Raises INVALID_FILTER unless `spec` is a JSON object whose keys are filter fields of `layer`
(network.filter_fields): a `values` field maps to a JSON array, a `range` field to an object
with optional numeric `min` and `max`.';

-- Whether a feature's `value` (JSON, NULL when the feature has none) passes the spec's `field`.
CREATE FUNCTION network.filter_match(spec jsonb, field text, value jsonb) RETURNS boolean
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT CASE
        WHEN NOT spec ? field THEN true
        -- A feature without a value never passes a constrained field.
        WHEN value IS NULL OR value = 'null'::jsonb THEN false
        WHEN jsonb_typeof(spec -> field) = 'array'
            THEN (spec -> field) @> jsonb_build_array(value)
        ELSE
            (NOT (spec -> field) ? 'min' OR value::numeric >= (spec -> field -> 'min')::numeric)
            AND (NOT (spec -> field) ? 'max' OR value::numeric <= (spec -> field -> 'max')::numeric)
    END;
$$;

COMMENT ON FUNCTION network.filter_match(jsonb, text, jsonb) IS
'True when a feature whose `field` has `value` passes `spec` (already checked by
check_filter_spec): any listed value (OR), or min <= value <= max. Raises no rule codes.';

CREATE FUNCTION network.pipes_filtered(spec jsonb) RETURNS SETOF network.pipes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('pipes', spec);
    RETURN QUERY
    SELECT p.*
    FROM network.pipes AS p
    WHERE
        network.filter_match(spec, 'pipe_class', to_jsonb(p.pipe_class))
        AND network.filter_match(spec, 'distribution_order', to_jsonb(p.distribution_order))
        AND network.filter_match(spec, 'material', to_jsonb(p.material))
        AND network.filter_match(spec, 'nominal_diameter', to_jsonb(p.nominal_diameter_mm))
        AND network.filter_match(spec, 'installation_year', to_jsonb(p.installation_year))
        AND network.filter_match(spec, 'asset_status', to_jsonb(p.asset_status))
        -- The derived Zone costs a spatial lookup per Pipe: only when the spec asks for it.
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.pipe_zone_id(p.geom))
            )
            ELSE true
        END;
END;
$$;

COMMENT ON FUNCTION network.pipes_filtered(jsonb) IS
'The Pipes passing filter spec `spec` (ui.md § Filters): a JSON object of field → list of values
(OR) or {min, max} (inclusive), fields combined with AND; {} passes every Pipe. Fields
(network.filter_fields): pipe_class, distribution_order, material, asset_status (coded values),
nominal_diameter and installation_year (ranges), zone (Zone codes of the derived Zone).
A Pipe without a value for a constrained field is filtered out. Raises INVALID_FILTER.';

-- The Nodes of one node type, filtered as the node layer `layer`. Each node type is a layer of
-- its own (ui.md § Filters), so the per-layer functions below share this one.
CREATE FUNCTION network.typed_nodes_filtered(
    layer text, node_type text, spec jsonb
) RETURNS SETOF network.nodes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec(layer, spec);
    RETURN QUERY
    SELECT n.*
    FROM network.nodes AS n
    WHERE
        n.node_type = typed_nodes_filtered.node_type
        AND network.filter_match(spec, 'asset_status', to_jsonb(n.asset_status))
        AND network.filter_match(spec, 'valve_kind', to_jsonb(n.valve_kind))
        AND network.filter_match(spec, 'normal_position', to_jsonb(n.normal_position))
        AND network.filter_match(spec, 'operable', to_jsonb(n.operable))
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(n.geom))
            )
            ELSE true
        END;
END;
$$;

COMMENT ON FUNCTION network.typed_nodes_filtered(text, text, jsonb) IS
'The Nodes of type `node_type` passing filter spec `spec` of node layer `layer`; called through
network.<layer>_filtered(spec). Raises INVALID_FILTER.';

CREATE FUNCTION network.valves_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('valves', 'Valve', spec);
$$;

COMMENT ON FUNCTION network.valves_filtered(jsonb) IS
'The Valve Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, valve_kind,
normal_position (coded values), operable (true/false), zone (Zone codes of the derived Zone).
Raises INVALID_FILTER.';

CREATE FUNCTION network.junctions_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('junctions', 'Junction', spec);
$$;

COMMENT ON FUNCTION network.junctions_filtered(jsonb) IS
'The Junction Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.hydrants_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('hydrants', 'Hydrant', spec);
$$;

COMMENT ON FUNCTION network.hydrants_filtered(jsonb) IS
'The Hydrant Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.bulk_meters_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('bulk_meters', 'Bulk Meter', spec);
$$;

COMMENT ON FUNCTION network.bulk_meters_filtered(jsonb) IS
'The Bulk Meter Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.pumps_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('pumps', 'Pump', spec);
$$;

COMMENT ON FUNCTION network.pumps_filtered(jsonb) IS
'The Pump Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.reservoirs_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('reservoirs', 'Reservoir', spec);
$$;

COMMENT ON FUNCTION network.reservoirs_filtered(jsonb) IS
'The Reservoir Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.sources_filtered(spec jsonb) RETURNS SETOF network.nodes
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT * FROM network.typed_nodes_filtered('sources', 'Source', spec);
$$;

COMMENT ON FUNCTION network.sources_filtered(jsonb) IS
'The Source Nodes passing filter spec `spec` (as network.pipes_filtered: field → list of values
(OR), fields combined with AND; {} passes all). Fields: asset_status, zone (Zone
codes of the derived Zone). Raises INVALID_FILTER.';

CREATE FUNCTION network.customers_filtered(spec jsonb) RETURNS SETOF network.customers
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('customers', spec);
    RETURN QUERY
    SELECT c.*
    FROM network.customers AS c
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    WHERE
        network.filter_match(spec, 'customer_status', to_jsonb(c.customer_status))
        AND network.filter_match(spec, 'golongan_tarif', to_jsonb(g.code))
        AND network.filter_match(spec, 'kelompok', to_jsonb(g.kelompok))
        AND network.filter_match(spec, 'meter_size', to_jsonb(c.meter_size))
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(c.geom))
            )
            ELSE true
        END;
END;
$$;

COMMENT ON FUNCTION network.customers_filtered(jsonb) IS
'The Customers (every Customer Status) passing filter spec `spec` (as network.pipes_filtered:
field → list of values (OR), fields combined with AND; {} passes all). Fields:
customer_status, kelompok, meter_size (coded values), golongan_tarif (Golongan Tarif codes),
zone (Zone codes of the derived Zone). Raises INVALID_FILTER.';

-- The options of one filter field: {value, code} with `value` as a filter spec holds it and
-- `code` as the tile property carries it.
CREATE FUNCTION network.filter_field_options(field text, domain text) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT CASE
        WHEN domain IS NOT NULL THEN (
            SELECT jsonb_agg(
                jsonb_build_object('value', cv.value, 'code', cv.short_code)
                ORDER BY cv.sort_order
            )
            FROM network.coded_values AS cv
            WHERE cv.domain = filter_field_options.domain
        )
        WHEN field = 'zone' THEN (
            SELECT jsonb_agg(jsonb_build_object('value', zn.code, 'code', zn.id) ORDER BY zn.code)
            FROM network.zones AS zn
        )
        WHEN field = 'golongan_tarif' THEN (
            SELECT jsonb_agg(jsonb_build_object('value', g.code, 'code', g.code) ORDER BY g.id)
            FROM network.golongan_tarif AS g
        )
        WHEN field = 'operable' THEN
            '[{"value": true, "code": true}, {"value": false, "code": false}]'::jsonb
    END;
$$;

CREATE FUNCTION network.filter_options() RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_object_agg(f.layer, f.fields)
    FROM (
        SELECT
            ff.layer,
            jsonb_agg(
                jsonb_build_object(
                    'field', ff.field,
                    'kind', ff.kind,
                    'property', ff.property,
                    'options', coalesce(network.filter_field_options(ff.field, ff.domain), '[]')
                )
                ORDER BY ff.sort_order
            ) AS fields
        FROM network.filter_fields AS ff
        GROUP BY ff.layer
    ) AS f;
$$;

COMMENT ON FUNCTION network.filter_options() IS
'The filter fields of every filter layer (pipes, valves, junctions, hydrants, bulk_meters, pumps,
reservoirs, sources, customers), as {layer: [{field, kind, property, options}]} in display
order. `kind` is values or range; `property` is the tile property the field matches on;
`options` (empty for ranges) are [{value, code}]: `value` as a filter spec holds it (the coded
value, Zone code, Golongan Tarif code or true/false) and `code` as the tile carries it (short
code, Zone id, ...). Raises no rule codes.';

-- migrate:down
DROP FUNCTION network.filter_options();
DROP FUNCTION network.filter_field_options(text, text);
DROP FUNCTION network.customers_filtered(jsonb);
DROP FUNCTION network.valves_filtered(jsonb);
DROP FUNCTION network.junctions_filtered(jsonb);
DROP FUNCTION network.hydrants_filtered(jsonb);
DROP FUNCTION network.bulk_meters_filtered(jsonb);
DROP FUNCTION network.pumps_filtered(jsonb);
DROP FUNCTION network.reservoirs_filtered(jsonb);
DROP FUNCTION network.sources_filtered(jsonb);
DROP FUNCTION network.typed_nodes_filtered(text, text, jsonb);
DROP FUNCTION network.pipes_filtered(jsonb);
DROP FUNCTION network.filter_match(jsonb, text, jsonb);
DROP FUNCTION network.check_filter_spec(text, jsonb);
DROP TABLE network.filter_fields;
