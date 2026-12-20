-- migrate:up
-- S12: the Validation Report (schema.md § Validation Report checks, US-18). Findings, not
-- rejections: every check reports data that breaks no enforced rule.

-- A reported feature as the Validation dock tab zooms to it (as network.search() gives it).
CREATE FUNCTION network.validation_feature(
    layer text, id bigint, code text, geom public.geometry
) RETURNS jsonb
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    SELECT jsonb_build_object(
        'layer', layer,
        'id', id,
        'code', code,
        'bbox', jsonb_build_array(st_xmin(b.box), st_ymin(b.box), st_xmax(b.box), st_ymax(b.box))
    )
    FROM (SELECT st_transform(geom, 4326)::box2d AS box) AS b;
$$;

COMMENT ON FUNCTION network.validation_feature(text, bigint, text, public.geometry) IS
'One reported feature as {layer (nodes, pipes or customers), id, code (Asset Code or Nomor
Sambungan), bbox [west, south, east, north] in EPSG:4326}. Raises no rule codes.';

CREATE FUNCTION network.validation_report()
RETURNS TABLE (check_code text, severity text, feature jsonb, message text)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
-- The planner's cost estimates for the geometry joins switch JIT on, and compiling takes longer
-- than the whole report runs without it (over 1 s of the 1.4 s on Karawaci).
SET jit = off
AS $$
DECLARE
    sources bigint[];
    supplied bigint[] := '{}';
BEGIN
    -- Check 5 reads supply off the analysis graph (network.analysis_edges, S10): a Closed Valve
    -- passes nothing, and a Node that is not In Service conducts nothing.
    SELECT coalesce(array_agg(2 * n.id), '{}') INTO sources
    FROM network.nodes AS n
    WHERE n.node_type = 'Source' AND n.asset_status = 'In Service';
    IF cardinality(sources) > 0 THEN
        SELECT coalesce(array_agg(DISTINCT r.node), '{}') || sources INTO supplied
        FROM pgr_breadthfirstsearch(
            'SELECT id, source, target, cost FROM network.analysis_edges',
            sources,
            directed => FALSE
        ) AS r;
    END IF;

    RETURN QUERY
    WITH ends AS (
        SELECT p.id AS pipe_id, e.node_id
        FROM network.pipes AS p
        CROSS JOIN LATERAL (VALUES (p.start_node_id), (p.end_node_id)) AS e (node_id)
    ),

    -- The longest piece of each Pipe in each Zone it touches. Checks 2 and 6 use the generator's
    -- tolerance (dummy-data.md § Valves): a boundary Node sits ~1 m inside one Zone, and a road
    -- clipping a Zone corner by under 3 m is not a crossing, so a Pipe only enters a Zone with
    -- a piece longer than 3 m. Zones drive the join so each polygon is prepared once.
    zone_pieces AS (
        SELECT
            p.id AS pipe_id,
            zn.id AS zone_id,
            CASE
                WHEN st_coveredby(p.geom, zn.geom) THEN st_length(p.geom)
                ELSE (
                    SELECT max(st_length(part.geom))
                    FROM st_dump(st_intersection(zn.geom, p.geom)) AS part
                )
            END AS longest_piece
        FROM network.zones AS zn
        INNER JOIN network.pipes AS p ON st_intersects(zn.geom, p.geom)
    ),

    -- Check 1: a non-Transmission Pipe meeting a Transmission Pipe at a Node other than the
    -- Reservoir or a Bulk Meter, which are where Transmission may hand over.
    adjacency AS (
        SELECT DISTINCT ON (p.id)
            'PIPE_CLASS_ADJACENCY' AS check_code,
            'Error' AS severity,
            network.validation_feature('pipes', p.id, p.asset_code, p.geom) AS feature,
            format(
                '%s Pipe joins Transmission Pipe %s at %s %s, not at a Reservoir or Bulk Meter',
                p.pipe_class, t.asset_code, n.node_type, n.asset_code
            ) AS message
        FROM ends AS e
        INNER JOIN network.pipes AS p ON e.pipe_id = p.id
        INNER JOIN network.nodes AS n ON e.node_id = n.id
        INNER JOIN ends AS te ON e.node_id = te.node_id
        INNER JOIN network.pipes AS t ON te.pipe_id = t.id
        WHERE
            p.pipe_class <> 'Transmission'
            AND t.pipe_class = 'Transmission'
            AND n.node_type NOT IN ('Reservoir', 'Bulk Meter')
        ORDER BY p.id, t.asset_code
    ),

    -- Check 2 (schema.md § Relationships): a Pipe with any length in a Zone has a Zone.
    no_zone AS (
        SELECT
            'NO_ZONE' AS check_code,
            'Warning' AS severity,
            network.validation_feature('nodes', n.id, n.asset_code, n.geom) AS feature,
            format('%s outside every Zone', n.node_type) AS message
        FROM network.nodes AS n
        WHERE NOT EXISTS (SELECT FROM network.zones AS zn WHERE st_intersects(zn.geom, n.geom))
        UNION ALL
        SELECT
            'NO_ZONE',
            'Warning',
            network.validation_feature('pipes', p.id, p.asset_code, p.geom),
            'Pipe with none of its length in a Zone'
        FROM network.pipes AS p
        WHERE NOT EXISTS (SELECT FROM zone_pieces AS z WHERE z.pipe_id = p.id AND z.longest_piece > 0)
        UNION ALL
        SELECT
            'NO_ZONE',
            'Warning',
            network.validation_feature('customers', c.id, c.nomor_sambungan, c.geom),
            'Customer outside every Zone'
        FROM network.customers AS c
        WHERE NOT EXISTS (SELECT FROM network.zones AS zn WHERE st_intersects(zn.geom, c.geom))
    ),

    -- Check 3 (rule 1): crossing Pipes are allowed, being at different depths, but worth a look.
    crossing AS (
        SELECT DISTINCT ON (p.id)
            'PIPE_CROSSING' AS check_code,
            'Warning' AS severity,
            network.validation_feature('pipes', p.id, p.asset_code, p.geom) AS feature,
            format('Pipe crosses Pipe %s with no Node', q.asset_code) AS message
        FROM network.pipes AS p
        INNER JOIN network.pipes AS q
            ON p.geom && q.geom AND p.id <> q.id AND st_crosses(p.geom, q.geom)
        ORDER BY p.id, q.asset_code
    ),

    far AS (
        SELECT
            'CUSTOMER_FAR_FROM_PIPE' AS check_code,
            'Error' AS severity,
            network.validation_feature('customers', c.id, c.nomor_sambungan, c.geom) AS feature,
            format(
                'Customer is %s m from its Pipe %s (more than 50 m)',
                round(st_distance(c.geom, p.geom)::numeric), p.asset_code
            ) AS message
        FROM network.customers AS c
        INNER JOIN network.pipes AS p ON c.pipe_id = p.id
        WHERE NOT st_dwithin(c.geom, p.geom, 50)
    ),

    reached AS (
        SELECT DISTINCT v.vertex FROM unnest(supplied) AS v (vertex)
    ),

    unsupplied AS (
        SELECT
            'UNSUPPLIED_PIPE' AS check_code,
            'Error' AS severity,
            network.validation_feature('pipes', p.id, p.asset_code, p.geom) AS feature,
            'In Service Pipe not reachable from the Source' AS message
        FROM network.analysis_edges AS a
        INNER JOIN network.pipes AS p ON a.id = p.id
        WHERE
            a.valve_id IS NULL
            AND NOT EXISTS (SELECT FROM reached AS r WHERE r.vertex = a.source)
            AND NOT EXISTS (SELECT FROM reached AS r WHERE r.vertex = a.target)
    ),

    entered AS (
        SELECT p.id, p.asset_code, p.geom, coalesce(array_agg(z.zone_id ORDER BY z.zone_id) FILTER (
            WHERE z.longest_piece > 3
        ), '{}') AS zones
        FROM network.pipes AS p
        LEFT JOIN zone_pieces AS z ON p.id = z.pipe_id
        GROUP BY p.id
    ),

    -- Check 6: a Pipe running into two Zones has no Node at the boundary at all; Pipes of two
    -- Zones meeting at a Node are open there unless it is a Closed Valve or a Bulk Meter.
    open_boundary_nodes AS (
        SELECT n.id, n.asset_code, n.node_type
        FROM ends AS e
        INNER JOIN entered AS p ON e.pipe_id = p.id
        INNER JOIN network.nodes AS n ON e.node_id = n.id
        WHERE
            cardinality(p.zones) = 1
            AND n.node_type <> 'Bulk Meter'
            AND n.normal_position IS DISTINCT FROM 'Closed'
        GROUP BY n.id, n.asset_code, n.node_type
        HAVING count(DISTINCT p.zones[1]) > 1
    ),

    open_boundary AS (
        SELECT
            'OPEN_ZONE_BOUNDARY' AS check_code,
            'Error' AS severity,
            network.validation_feature('pipes', p.id, p.asset_code, p.geom) AS feature,
            'Pipe crosses a Zone boundary with no Node there' AS message
        FROM entered AS p
        WHERE cardinality(p.zones) > 1
        UNION ALL
        (
            SELECT DISTINCT ON (p.id)
                'OPEN_ZONE_BOUNDARY',
                'Error',
                network.validation_feature('pipes', p.id, p.asset_code, p.geom),
                format(
                    'Pipe meets a Pipe of another Zone at %s %s, not at a Closed Valve or '
                    'Bulk Meter',
                    n.node_type, n.asset_code
                )
            FROM open_boundary_nodes AS n
            INNER JOIN ends AS e ON n.id = e.node_id
            INNER JOIN entered AS p ON e.pipe_id = p.id
            WHERE cardinality(p.zones) = 1
            ORDER BY p.id, n.asset_code
        )
    ),

    -- Check 7 (rules 3 and 10): the minimum degree is not enforced.
    lonely AS (
        SELECT
            'NODE_WITHOUT_PIPES' AS check_code,
            'Warning' AS severity,
            network.validation_feature('nodes', n.id, n.asset_code, n.geom) AS feature,
            format('%s with no Pipes', n.node_type) AS message
        FROM network.nodes AS n
        WHERE NOT EXISTS (SELECT FROM ends AS e WHERE e.node_id = n.id)
    ),

    -- Check 8 (rule 5): deleting such a Junction would merge its two Pipes.
    mergeable AS (
        SELECT
            'MERGEABLE_JUNCTION' AS check_code,
            'Warning' AS severity,
            network.validation_feature('nodes', n.id, n.asset_code, n.geom) AS feature,
            'Junction between two Pipes with identical attributes: merge them' AS message
        FROM network.nodes AS n
        INNER JOIN ends AS e ON n.id = e.node_id
        INNER JOIN network.pipes AS p ON e.pipe_id = p.id
        WHERE n.node_type = 'Junction'
        GROUP BY n.id
        HAVING
            count(DISTINCT p.id) = 2
            AND count(*) = 2
            AND count(DISTINCT row(
                p.pipe_class, p.distribution_order, p.material, p.nominal_diameter_mm,
                p.asset_status
            )) = 1
    ),

    findings AS (
        SELECT 1 AS n, * FROM adjacency
        UNION ALL SELECT 2, * FROM no_zone
        UNION ALL SELECT 3, * FROM crossing
        UNION ALL SELECT 4, * FROM far
        UNION ALL SELECT 5, * FROM unsupplied
        UNION ALL SELECT 6, * FROM open_boundary
        UNION ALL SELECT 7, * FROM lonely
        UNION ALL SELECT 8, * FROM mergeable
    )

    SELECT f.check_code, f.severity, f.feature, f.message
    FROM findings AS f
    ORDER BY f.n, f.feature ->> 'layer', f.feature ->> 'code';
END;
$$;

COMMENT ON FUNCTION network.validation_report() IS
'The Validation Report (schema.md § Validation Report checks): one row per finding, {check_code,
severity (Error or Warning), feature (as network.validation_feature()), message}, in check
order, then by layer and code. Findings break no enforced rule; the function raises no rule
codes and changes nothing.';

-- migrate:down
DROP FUNCTION network.validation_report();
DROP FUNCTION network.validation_feature(text, bigint, text, public.geometry);
