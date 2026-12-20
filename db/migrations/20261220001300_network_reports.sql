-- migrate:up
-- S15: the four fixed reports (docs/spec/ui.md § Reports), built on network.<layer>_filtered().
-- Each report returns one JSON document: {report, columns, rows, total, filters}.

-- The reports and what each one offers. `filter_layers` are the filter specs it applies.
CREATE TABLE network.reports (
    name text PRIMARY KEY,
    min_group_by integer NOT NULL,
    max_group_by integer NOT NULL,
    filter_layers text[] NOT NULL,
    sort_order integer NOT NULL
);

COMMENT ON TABLE network.reports IS
'The four reports (ui.md § Reports): how many group-by fields each takes and which layers'' filter
specs apply to it. Read-only; changed only by migration.';

INSERT INTO network.reports (name, min_group_by, max_group_by, filter_layers, sort_order)
VALUES
    ('pipe_length', 1, 2, ARRAY['pipes'], 1),
    ('customer_count', 1, 2, ARRAY['customers'], 2),
    (
        'asset_count', 0, 2,
        ARRAY[
            'junctions', 'valves', 'hydrants', 'bulk_meters', 'pumps', 'reservoirs', 'sources'
        ],
        3
    ),
    ('zone_summary', 0, 0, ARRAY['pipes', 'customers', 'valves', 'bulk_meters'], 4);

-- The group-by fields of each report, in the order the Reports dialog offers them.
CREATE TABLE network.report_fields (
    report text NOT NULL REFERENCES network.reports (name),
    field text NOT NULL,
    sort_order integer NOT NULL,
    PRIMARY KEY (report, field)
);

COMMENT ON TABLE network.report_fields IS
'The group-by fields each report offers (ui.md § Reports). Read-only; changed only by migration.';

INSERT INTO network.report_fields (report, field, sort_order)
VALUES
    ('pipe_length', 'pipe_class', 1),
    ('pipe_length', 'distribution_order', 2),
    ('pipe_length', 'material', 3),
    ('pipe_length', 'nominal_diameter', 4),
    ('pipe_length', 'installation_decade', 5),
    ('pipe_length', 'asset_status', 6),
    ('pipe_length', 'zone', 7),
    ('customer_count', 'zone', 1),
    ('customer_count', 'customer_status', 2),
    ('customer_count', 'golongan_tarif', 3),
    ('customer_count', 'kelompok', 4),
    ('customer_count', 'meter_size', 5),
    ('asset_count', 'asset_status', 1),
    ('asset_count', 'zone', 2),
    ('asset_count', 'valve_kind', 3),
    ('asset_count', 'operable', 4);

-- Rejects a group-by the report does not offer, a repeated one or the wrong number, and filter
-- specs that are not {layer: spec} over the filter layers with valid specs.
CREATE FUNCTION network.check_report_params(
    report text, group_by text[], filters jsonb
) RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
DECLARE
    r network.reports;
    n integer := coalesce(cardinality(group_by), 0);
    entry record;
BEGIN
    SELECT * INTO STRICT r FROM network.reports AS rp WHERE rp.name = report;
    IF n < r.min_group_by OR n > r.max_group_by THEN
        PERFORM network.reject('INVALID_GROUP_BY', format(
            'Report %s takes %s to %s group-by fields', report, r.min_group_by, r.max_group_by
        ));
    END IF;
    IF n > 0 AND (
        array_position(group_by, NULL) IS NOT NULL
        OR (SELECT count(DISTINCT g) FROM unnest(group_by) AS g) < n
        OR EXISTS (
            SELECT FROM unnest(group_by) AS g
            WHERE NOT EXISTS (
                SELECT FROM network.report_fields AS rf
                WHERE rf.report = check_report_params.report AND rf.field = g
            )
        )
    ) THEN
        PERFORM network.reject('INVALID_GROUP_BY', format(
            'Report %s cannot group by %s', report, array_to_string(group_by, ', ', 'NULL')
        ));
    END IF;

    IF filters IS NULL OR jsonb_typeof(filters) <> 'object' THEN
        PERFORM network.reject('INVALID_FILTER', 'Report filters are a JSON object of layers');
    END IF;
    FOR entry IN SELECT e.key, e.value FROM jsonb_each(filters) AS e LOOP
        IF NOT EXISTS (SELECT FROM network.filter_fields AS ff WHERE ff.layer = entry.key) THEN
            PERFORM network.reject(
                'INVALID_FILTER', format('%L is not a filter layer', entry.key)
            );
        END IF;
        PERFORM network.check_filter_spec(entry.key, entry.value);
    END LOOP;
END;
$$;

COMMENT ON FUNCTION network.check_report_params(text, text[], jsonb) IS
'Raises INVALID_GROUP_BY unless `group_by` is distinct fields of network.report_fields for
`report`, as many as network.reports allows; raises INVALID_FILTER unless `filters` is a JSON
object of filter layer → filter spec (network.check_filter_spec).';

-- The result document. `grouped` rows carry the group-by values as k (an array) and the measures
-- as m (an object), in any order; the row with g <> 0 is the total (GROUPING SETS ... ()).
CREATE FUNCTION network.report_document(
    report text, group_by text[], measures text[], filters jsonb, grouped jsonb
) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object(
        'report', report,
        'columns', to_jsonb(coalesce(group_by, '{}') || measures),
        'rows', coalesce(
            (
                SELECT jsonb_agg(
                    coalesce(
                        (
                            SELECT jsonb_object_agg(f.field, r.value -> 'k' -> (f.i::integer - 1))
                            FROM unnest(group_by) WITH ORDINALITY AS f (field, i)
                        ),
                        '{}'
                    ) || (r.value -> 'm')
                    -- Group order, with a missing value (JSON null) after the others.
                    ORDER BY
                        r.value -> 'k' -> 0 = 'null', r.value -> 'k' -> 0,
                        r.value -> 'k' -> 1 = 'null', r.value -> 'k' -> 1,
                        r.value -> 'k' -> 2 = 'null', r.value -> 'k' -> 2
                )
                FROM jsonb_array_elements(grouped) AS r (value)
                WHERE (r.value -> 'g')::integer = 0
            ),
            '[]'
        ),
        'total', (
            SELECT r.value -> 'm'
            FROM jsonb_array_elements(grouped) AS r (value)
            WHERE (r.value -> 'g')::integer <> 0
        ),
        -- The filter specs that applied: the report's layers with a non-empty spec.
        'filters', coalesce(
            (
                SELECT jsonb_object_agg(l.layer, filters -> l.layer ORDER BY l.layer)
                FROM network.reports AS rp
                CROSS JOIN LATERAL unnest(rp.filter_layers) AS l (layer)
                WHERE rp.name = report AND filters -> l.layer NOT IN ('{}', 'null')
            ),
            '{}'
        )
    );
$$;

CREATE FUNCTION network.report_pipe_length(
    group_by text[], filters jsonb, zone_id bigint
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    by_zone boolean := 'zone' = ANY(group_by) OR zone_id IS NOT NULL;
    grouped jsonb;
BEGIN
    PERFORM network.check_report_params('pipe_length', group_by, filters);
    WITH facts AS (
        SELECT
            p.length_m,
            jsonb_build_object(
                'pipe_class', p.pipe_class,
                'distribution_order', p.distribution_order,
                'material', p.material,
                'nominal_diameter', p.nominal_diameter_mm,
                'installation_decade', p.installation_year / 10 * 10,
                'asset_status', p.asset_status,
                'zone', zn.code
            ) AS keys
        FROM network.pipes_filtered(coalesce(filters -> 'pipes', '{}')) AS p
        LEFT JOIN network.zones AS zn
            ON by_zone AND zn.id = network.pipe_zone_id(p.geom)
        WHERE report_pipe_length.zone_id IS NULL OR zn.id = report_pipe_length.zone_id
    ),

    rows AS (
        SELECT
            grouping(f.keys -> group_by[1], f.keys -> group_by[2]) AS g,
            jsonb_build_array(f.keys -> group_by[1], f.keys -> group_by[2]) AS k,
            jsonb_build_object('length_km', coalesce(sum(f.length_m), 0) / 1000) AS m
        FROM facts AS f
        GROUP BY GROUPING SETS ((f.keys -> group_by[1], f.keys -> group_by[2]), ())
    )

    SELECT jsonb_agg(jsonb_build_object('g', r.g, 'k', r.k, 'm', r.m)) INTO grouped
    FROM rows AS r;
    RETURN network.report_document('pipe_length', group_by, ARRAY['length_km'], filters, grouped);
END;
$$;

COMMENT ON FUNCTION network.report_pipe_length(text[], jsonb, bigint) IS
'Pipe Length (km) by 1-2 of: pipe_class, distribution_order, material, nominal_diameter,
installation_decade (1990 = 1990-1999), asset_status, zone (code of the derived Zone). `filters`
is {layer: filter spec}; its `pipes` spec applies (network.pipes_filtered). `zone_id` (NULL: the
whole network) keeps the Pipes whose derived Zone it is. Returns {report, columns (group-bys,
then length_km), rows [{field: value, ..., length_km}] in group order (a missing value is null),
total {length_km}, filters (the specs that applied)}. Raises INVALID_GROUP_BY, INVALID_FILTER.';

CREATE FUNCTION network.report_customer_count(
    group_by text[], filters jsonb, zone_id bigint
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    by_zone boolean := 'zone' = ANY(group_by) OR zone_id IS NOT NULL;
    grouped jsonb;
BEGIN
    PERFORM network.check_report_params('customer_count', group_by, filters);
    WITH facts AS (
        SELECT jsonb_build_object(
            'zone', zn.code,
            'customer_status', c.customer_status,
            'golongan_tarif', g.code,
            'kelompok', g.kelompok,
            'meter_size', c.meter_size
        ) AS keys
        FROM network.customers_filtered(coalesce(filters -> 'customers', '{}')) AS c
        LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
        LEFT JOIN network.zones AS zn
            ON by_zone AND zn.id = network.point_zone_id(c.geom)
        WHERE report_customer_count.zone_id IS NULL OR zn.id = report_customer_count.zone_id
    ),

    rows AS (
        SELECT
            grouping(f.keys -> group_by[1], f.keys -> group_by[2]) AS g,
            jsonb_build_array(f.keys -> group_by[1], f.keys -> group_by[2]) AS k,
            jsonb_build_object('count', count(*)) AS m
        FROM facts AS f
        GROUP BY GROUPING SETS ((f.keys -> group_by[1], f.keys -> group_by[2]), ())
    )

    SELECT jsonb_agg(jsonb_build_object('g', r.g, 'k', r.k, 'm', r.m)) INTO grouped
    FROM rows AS r;
    RETURN network.report_document('customer_count', group_by, ARRAY['count'], filters, grouped);
END;
$$;

COMMENT ON FUNCTION network.report_customer_count(text[], jsonb, bigint) IS
'Customer Count (every Customer Status) by 1-2 of: zone (code of the derived Zone),
customer_status, golongan_tarif (code), kelompok, meter_size. `filters` is {layer: filter spec};
its `customers` spec applies. `zone_id` (NULL: the whole network) keeps the Customers in that
Zone. Returns {report, columns (group-bys, then count), rows [{field: value, ..., count}], total
{count}, filters (the specs that applied)}. Raises INVALID_GROUP_BY, INVALID_FILTER.';

CREATE FUNCTION network.report_asset_count(
    group_by text[], filters jsonb, zone_id bigint
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    by_zone boolean := 'zone' = ANY(group_by) OR zone_id IS NOT NULL;
    grouped jsonb;
BEGIN
    PERFORM network.check_report_params('asset_count', group_by, filters);
    WITH facts AS (
        SELECT jsonb_build_object(
            'node_type', n.node_type,
            'asset_status', n.asset_status,
            'zone', zn.code,
            'valve_kind', n.valve_kind,
            'operable', n.operable
        ) AS keys
        -- Each node type is a filter layer of its own (ui.md § Filters).
        FROM (
            VALUES
                ('junctions', 'Junction'),
                ('valves', 'Valve'),
                ('hydrants', 'Hydrant'),
                ('bulk_meters', 'Bulk Meter'),
                ('pumps', 'Pump'),
                ('reservoirs', 'Reservoir'),
                ('sources', 'Source')
        ) AS l (layer, node_type)
        CROSS JOIN LATERAL network.typed_nodes_filtered(
            l.layer, l.node_type, coalesce(filters -> l.layer, '{}')
        ) AS n
        LEFT JOIN network.zones AS zn
            ON by_zone AND zn.id = network.point_zone_id(n.geom)
        WHERE report_asset_count.zone_id IS NULL OR zn.id = report_asset_count.zone_id
    ),

    rows AS (
        SELECT
            grouping(
                f.keys -> 'node_type', f.keys -> group_by[1], f.keys -> group_by[2]
            ) AS g,
            jsonb_build_array(
                f.keys -> 'node_type', f.keys -> group_by[1], f.keys -> group_by[2]
            ) AS k,
            jsonb_build_object('count', count(*)) AS m
        FROM facts AS f
        GROUP BY GROUPING SETS (
            (f.keys -> 'node_type', f.keys -> group_by[1], f.keys -> group_by[2]), ()
        )
    )

    SELECT jsonb_agg(jsonb_build_object('g', r.g, 'k', r.k, 'm', r.m)) INTO grouped
    FROM rows AS r;
    RETURN network.report_document(
        'asset_count', ARRAY['node_type'] || group_by, ARRAY['count'], filters, grouped
    );
END;
$$;

COMMENT ON FUNCTION network.report_asset_count(text[], jsonb, bigint) IS
'Asset Count: Nodes per node_type, and by 0-2 of: asset_status, zone (code of the derived Zone),
valve_kind, operable (null on other node types). `filters` is {layer: filter spec}; each node
type''s spec applies (junctions, valves, hydrants, bulk_meters, pumps, reservoirs, sources).
`zone_id` (NULL: the whole network) keeps the Nodes in that Zone. Returns {report, columns
(node_type, the group-bys, then count), rows [{node_type, field: value, ..., count}], total
{count}, filters (the specs that applied)}. Raises INVALID_GROUP_BY, INVALID_FILTER.';

CREATE FUNCTION network.report_zone_summary(
    group_by text[], filters jsonb, zone_id bigint
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    grouped jsonb;
BEGIN
    PERFORM network.check_report_params('zone_summary', group_by, filters);
    WITH scope AS (
        SELECT zn.id, zn.code, zn.name, zn.supply_zone, zn.geom
        FROM network.zones AS zn
        WHERE report_zone_summary.zone_id IS NULL OR zn.id = report_zone_summary.zone_id
    ),

    -- A Zone scope only looks at the features near that Zone (the && prefilter).
    pipes AS (
        SELECT
            network.pipe_zone_id(p.geom) AS zone_id,
            sum(p.length_m) AS length_m
        FROM network.pipes_filtered(coalesce(filters -> 'pipes', '{}')) AS p
        WHERE
            report_zone_summary.zone_id IS NULL
            OR EXISTS (SELECT FROM scope AS sc WHERE sc.geom && p.geom)
        GROUP BY 1
    ),

    customers AS (
        SELECT
            network.point_zone_id(c.geom) AS zone_id,
            count(*) FILTER (WHERE c.customer_status = 'Active') AS active,
            count(*) FILTER (WHERE c.customer_status = 'Temporarily Closed') AS closed,
            count(*) FILTER (WHERE c.customer_status = 'Disconnected') AS disconnected
        FROM network.customers_filtered(coalesce(filters -> 'customers', '{}')) AS c
        WHERE
            report_zone_summary.zone_id IS NULL
            OR EXISTS (SELECT FROM scope AS sc WHERE sc.geom && c.geom)
        GROUP BY 1
    ),

    valves AS (
        SELECT
            network.point_zone_id(n.geom) AS zone_id,
            count(*) AS valves,
            count(*) FILTER (WHERE NOT n.operable) AS inoperable
        FROM network.valves_filtered(coalesce(filters -> 'valves', '{}')) AS n
        GROUP BY 1
    ),

    bulk_meters AS (
        SELECT
            network.point_zone_id(n.geom) AS zone_id,
            count(*) AS bulk_meters
        FROM network.bulk_meters_filtered(coalesce(filters -> 'bulk_meters', '{}')) AS n
        GROUP BY 1
    ),

    summary AS (
        SELECT
            sc.code,
            sc.name,
            sc.supply_zone,
            coalesce(p.length_m, 0) / 1000 AS pipe_km,
            coalesce(c.active, 0) AS active,
            coalesce(c.closed, 0) AS closed,
            coalesce(c.disconnected, 0) AS disconnected,
            coalesce(v.valves, 0) AS valves,
            coalesce(v.inoperable, 0) AS inoperable,
            coalesce(b.bulk_meters, 0) AS bulk_meters
        FROM scope AS sc
        LEFT JOIN pipes AS p ON sc.id = p.zone_id
        LEFT JOIN customers AS c ON sc.id = c.zone_id
        LEFT JOIN valves AS v ON sc.id = v.zone_id
        LEFT JOIN bulk_meters AS b ON sc.id = b.zone_id
    ),

    rows AS (
        SELECT
            grouping(sm.code, sm.name, sm.supply_zone) AS g,
            jsonb_build_array(sm.code, sm.name, sm.supply_zone) AS k,
            jsonb_build_object(
                'pipe_km', coalesce(sum(sm.pipe_km), 0),
                'customers_active', coalesce(sum(sm.active), 0),
                'customers_temporarily_closed', coalesce(sum(sm.closed), 0),
                'customers_disconnected', coalesce(sum(sm.disconnected), 0),
                'valves', coalesce(sum(sm.valves), 0),
                'inoperable_valves', coalesce(sum(sm.inoperable), 0),
                'bulk_meters', coalesce(sum(sm.bulk_meters), 0)
            ) AS m
        FROM summary AS sm
        GROUP BY GROUPING SETS ((sm.code, sm.name, sm.supply_zone), ())
    )

    SELECT jsonb_agg(jsonb_build_object('g', r.g, 'k', r.k, 'm', r.m)) INTO grouped
    FROM rows AS r;
    RETURN network.report_document(
        'zone_summary',
        ARRAY['zone', 'zone_name', 'supply_zone'],
        ARRAY[
            'pipe_km', 'customers_active', 'customers_temporarily_closed',
            'customers_disconnected', 'valves', 'inoperable_valves', 'bulk_meters'
        ],
        filters,
        grouped
    );
END;
$$;

COMMENT ON FUNCTION network.report_zone_summary(text[], jsonb, bigint) IS
'Zone Summary: one row per Zone (or only Zone `zone_id`; NULL: every Zone) with zone (code),
zone_name, supply_zone, pipe_km, customers_active, customers_temporarily_closed,
customers_disconnected, valves, inoperable_valves (Operable = no) and bulk_meters, each counted
in its derived Zone. `group_by` must be empty. `filters` is {layer: filter spec}; the pipes,
customers, valves and bulk_meters specs apply. Returns {report, columns, rows, total (the
measures summed), filters (the specs that applied)}. Raises INVALID_GROUP_BY, INVALID_FILTER.';

CREATE FUNCTION network.report_options() RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_agg(
        jsonb_build_object(
            'name', rp.name,
            'group_by', coalesce(
                (
                    SELECT jsonb_agg(rf.field ORDER BY rf.sort_order)
                    FROM network.report_fields AS rf
                    WHERE rf.report = rp.name
                ),
                '[]'
            ),
            'min_group_by', rp.min_group_by,
            'max_group_by', rp.max_group_by,
            'filter_layers', to_jsonb(rp.filter_layers)
        )
        ORDER BY rp.sort_order
    )
    FROM network.reports AS rp;
$$;

COMMENT ON FUNCTION network.report_options() IS
'The reports for the Reports dialog, in display order: [{name, group_by (the fields it offers),
min_group_by, max_group_by, filter_layers (whose filter specs apply)}]. Raises no rule codes.';

-- migrate:down
DROP FUNCTION network.report_options();
DROP FUNCTION network.report_zone_summary(text[], jsonb, bigint);
DROP FUNCTION network.report_asset_count(text[], jsonb, bigint);
DROP FUNCTION network.report_customer_count(text[], jsonb, bigint);
DROP FUNCTION network.report_pipe_length(text[], jsonb, bigint);
DROP FUNCTION network.report_document(text, text[], text[], jsonb, jsonb);
DROP FUNCTION network.check_report_params(text, text[], jsonb);
DROP TABLE network.report_fields;
DROP TABLE network.reports;
