-- migrate:up
-- S17: the Zone Summary at city scale. The same report, but each feature's derived Zone is
-- found set-based (Zones driving a spatial join) instead of one network.point_zone_id() or
-- network.pipe_zone_id() call per feature. Behaviour is unchanged (db/tests/
-- test_reports_karawaci.py compares it with the per-feature functions).

CREATE OR REPLACE FUNCTION network.report_zone_summary(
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

    -- Each feature in its derived Zone, as network.pipe_zone_id() and network.point_zone_id()
    -- give it, but set-based with the Zones driving the join, so each polygon is prepared
    -- once (one call per feature tested every point against an unprepared polygon: ~6 s for
    -- 200k Customers, serially). MATERIALIZED keeps the Zones on the outside of the join;
    -- the filtered features are then joined by id. A Zone scope only looks at the features
    -- near that Zone (the && prefilter); all Zones still compete for them.
    pipe_zones AS MATERIALIZED (
        SELECT DISTINCT ON (zp.id)
            zp.id,
            zp.zone_id
        FROM (
            SELECT
                p.id,
                zn.id AS zone_id,
                -- Most Pipes lie in one Zone: only measure the overlaps when there are more.
                CASE
                    WHEN count(*) OVER (PARTITION BY p.id) = 1 THEN 0
                    ELSE st_length(st_intersection(zn.geom, p.geom))
                END AS overlap
            FROM network.zones AS zn
            INNER JOIN network.pipes AS p ON st_intersects(zn.geom, p.geom)
            WHERE
                report_zone_summary.zone_id IS NULL
                OR EXISTS (SELECT FROM scope AS sc WHERE sc.geom && p.geom)
        ) AS zp
        ORDER BY zp.id ASC, zp.overlap DESC, zp.zone_id ASC
    ),

    customer_zones AS MATERIALIZED (
        SELECT DISTINCT ON (c.id)
            c.id,
            zn.id AS zone_id
        FROM network.zones AS zn
        INNER JOIN network.customers AS c ON st_intersects(zn.geom, c.geom)
        WHERE
            report_zone_summary.zone_id IS NULL
            OR EXISTS (SELECT FROM scope AS sc WHERE sc.geom && c.geom)
        ORDER BY c.id ASC, zn.id ASC
    ),

    node_zones AS MATERIALIZED (
        SELECT DISTINCT ON (n.id)
            n.id,
            zn.id AS zone_id
        FROM network.zones AS zn
        INNER JOIN network.nodes AS n ON st_intersects(zn.geom, n.geom)
        WHERE
            n.node_type IN ('Valve', 'Bulk Meter')
            AND (
                report_zone_summary.zone_id IS NULL
                OR EXISTS (SELECT FROM scope AS sc WHERE sc.geom && n.geom)
            )
        ORDER BY n.id ASC, zn.id ASC
    ),

    pipes AS (
        SELECT
            z.zone_id,
            sum(p.length_m) AS length_m
        FROM network.pipes_filtered(coalesce(filters -> 'pipes', '{}')) AS p
        INNER JOIN pipe_zones AS z ON p.id = z.id
        GROUP BY 1
    ),

    customers AS (
        SELECT
            z.zone_id,
            count(*) FILTER (WHERE c.customer_status = 'Active') AS active,
            count(*) FILTER (WHERE c.customer_status = 'Temporarily Closed') AS closed,
            count(*) FILTER (WHERE c.customer_status = 'Disconnected') AS disconnected
        FROM network.customers_filtered(coalesce(filters -> 'customers', '{}')) AS c
        INNER JOIN customer_zones AS z ON c.id = z.id
        GROUP BY 1
    ),

    valves AS (
        SELECT
            z.zone_id,
            count(*) AS valves,
            count(*) FILTER (WHERE NOT n.operable) AS inoperable
        FROM network.valves_filtered(coalesce(filters -> 'valves', '{}')) AS n
        INNER JOIN node_zones AS z ON n.id = z.id
        GROUP BY 1
    ),

    bulk_meters AS (
        SELECT
            z.zone_id,
            count(*) AS bulk_meters
        FROM network.bulk_meters_filtered(coalesce(filters -> 'bulk_meters', '{}')) AS n
        INNER JOIN node_zones AS z ON n.id = z.id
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

-- migrate:down
CREATE OR REPLACE FUNCTION network.report_zone_summary(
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
