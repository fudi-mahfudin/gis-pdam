-- migrate:up
-- S10: the analysis graph and Valve Isolation (schema.md § Analysis semantics).
--
-- Isolation Segments are computed per call, not precomputed: a segment depends on the failed
-- Valves of each request, and on Karawaci one call (three breadth-first searches over the whole
-- graph) meets the 1 s p95 target (`just perf`, 5 clients, dev machine: p50 551 ms, p95 606 ms
-- on Tertiary breaks), so a refreshed table would only add triggers on every write. If S17
-- misses the target on the reference VM, precompute network.analysis_edges first.

-- The analysis graph as pgRouting edges (id, source, target, cost). Only In Service Pipes are
-- edges. Vertex 2n is Node n. A Valve is split in two: the side of its second Pipe (by id) is
-- vertex 2n + 1, and a zero-length valve edge (id = -n) joins both sides, so closing the Valve
-- is leaving its edge out. A Node that is not In Service conducts nothing: each Pipe end on it
-- gets a vertex of its own (negative). Normally closed Valves have no edge (always closed).
CREATE VIEW network.analysis_edges AS
WITH ends AS (
    SELECT
        p.id AS pipe_id,
        e.at_end,
        n.id AS node_id,
        n.node_type,
        n.asset_status,
        n.valve_kind,
        n.normal_position,
        n.operable,
        row_number() OVER (PARTITION BY n.id ORDER BY p.id, e.at_end) AS side,
        count(*) OVER (PARTITION BY n.id) AS degree
    FROM network.pipes AS p
    CROSS JOIN LATERAL (VALUES (0, p.start_node_id), (1, p.end_node_id)) AS e (at_end, node_id)
    INNER JOIN network.nodes AS n ON e.node_id = n.id
    WHERE p.asset_status = 'In Service'
),

vertices AS (
    SELECT
        pipe_id,
        at_end,
        CASE
            WHEN asset_status <> 'In Service' THEN -(2 * pipe_id + at_end) - 1
            WHEN node_type = 'Valve' AND side = 2 THEN 2 * node_id + 1
            ELSE 2 * node_id
        END AS vertex
    FROM ends
)

SELECT
    p.id,
    max(v.vertex) FILTER (WHERE v.at_end = 0) AS source,
    max(v.vertex) FILTER (WHERE v.at_end = 1) AS target,
    max(p.length_m) AS cost,
    NULL::bigint AS valve_id,
    FALSE AS closable
FROM vertices AS v
INNER JOIN network.pipes AS p ON v.pipe_id = p.id
GROUP BY p.id
UNION ALL
SELECT
    -e.node_id AS id,
    2 * e.node_id AS source,
    2 * e.node_id + 1 AS target,
    0 AS cost,
    e.node_id AS valve_id,
    coalesce(e.valve_kind IN ('Gate', 'Butterfly') AND e.operable, FALSE) AS closable
FROM ends AS e
WHERE
    e.node_type = 'Valve'
    AND e.asset_status = 'In Service'
    AND e.normal_position = 'Open'
    AND e.degree = 2
    AND e.side = 1;

COMMENT ON VIEW network.analysis_edges IS
'The analysis graph (schema.md § Analysis semantics) as pgRouting edges: In Service Pipes
(id = Pipe id, cost = length in m) and the valve edges of open In Service Valves (id = -Valve
id, cost 0, valve_id set; closable = Gate or Butterfly and Operable). Vertex 2n is Node n; a
Valve''s second side is 2n + 1. Undirected: hydraulic flow direction is ignored.';

-- Pipes as the dock''s Pipes tab lists them (ui.md § Valve Isolation and trace).
CREATE FUNCTION network.analysis_pipes(pipe_ids bigint[]) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'id', p.id,
        'asset_code', p.asset_code,
        'pipe_class', p.pipe_class,
        'distribution_order', p.distribution_order,
        'nominal_diameter_mm', p.nominal_diameter_mm,
        'material', p.material,
        'customer_count', (SELECT count(*) FROM network.customers AS c WHERE c.pipe_id = p.id),
        'bbox', jsonb_build_array(
            st_xmin(b.box), st_ymin(b.box), st_xmax(b.box), st_ymax(b.box)
        )
    ) ORDER BY p.asset_code), '[]')
    FROM network.pipes AS p
    CROSS JOIN LATERAL (SELECT st_transform(p.geom, 4326)::box2d AS box) AS b
    WHERE p.id = ANY(pipe_ids);
$$;

COMMENT ON FUNCTION network.analysis_pipes(bigint[]) IS
'The Pipes `pipe_ids` as [{id, asset_code, pipe_class, distribution_order,
nominal_diameter_mm, material, customer_count, bbox [west, south, east, north] in EPSG:4326}]
ordered by Asset Code. Raises no rule codes.';

CREATE FUNCTION network.analysis_valves(valve_ids bigint[]) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'id', n.id,
        'asset_code', n.asset_code,
        'valve_kind', n.valve_kind,
        'diameter_mm', n.diameter_mm,
        'lon', st_x(st_transform(n.geom, 4326)),
        'lat', st_y(st_transform(n.geom, 4326))
    ) ORDER BY n.asset_code), '[]')
    FROM network.nodes AS n
    WHERE n.id = ANY(valve_ids) AND n.node_type = 'Valve';
$$;

COMMENT ON FUNCTION network.analysis_valves(bigint[]) IS
'The Valves `valve_ids` as [{id, asset_code, valve_kind, diameter_mm, lon, lat (EPSG:4326)}]
ordered by Asset Code; ids that are not Valves are left out. Raises no rule codes.';

-- The Customers who lose supply: Active and Temporarily Closed only (ui.md: Disconnected
-- Customers are excluded).
CREATE FUNCTION network.analysis_customers(pipe_ids bigint[]) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'id', c.id,
        'nomor_sambungan', c.nomor_sambungan,
        'name', c.name,
        'address', c.address,
        'golongan_tarif', g.code,
        'customer_status', c.customer_status,
        'pipe', jsonb_build_object('id', p.id, 'asset_code', p.asset_code),
        'lon', st_x(st_transform(c.geom, 4326)),
        'lat', st_y(st_transform(c.geom, 4326))
    ) ORDER BY c.nomor_sambungan), '[]')
    FROM network.customers AS c
    INNER JOIN network.pipes AS p ON c.pipe_id = p.id
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    WHERE
        c.pipe_id = ANY(pipe_ids)
        AND c.customer_status IN ('Active', 'Temporarily Closed');
$$;

COMMENT ON FUNCTION network.analysis_customers(bigint[]) IS
'The Active and Temporarily Closed Customers on the Pipes `pipe_ids` as [{id, nomor_sambungan,
name, address, golongan_tarif (code), customer_status, pipe {id, asset_code}, lon, lat}]
ordered by Nomor Sambungan. Raises no rule codes.';

CREATE FUNCTION network.isolate(pipe_id bigint, failed_valve_ids bigint[]) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    failed bigint[] := coalesce(failed_valve_ids, '{}');
    all_edges text := 'SELECT id, source, target, cost FROM network.analysis_edges';
    start_vertex bigint;
    sources bigint[];
    segment_pipes bigint[] := '{}';
    valves bigint[] := '{}';
    unsupplied bigint[] := '{}';
BEGIN
    IF NOT EXISTS (SELECT FROM network.pipes AS p WHERE p.id = isolate.pipe_id) THEN
        PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Pipe %s', pipe_id));
    END IF;
    -- The vertex of the Pipe's start as network.analysis_edges numbers it, found without
    -- building the whole graph.
    SELECT
        CASE
            WHEN n.asset_status <> 'In Service' THEN -(2 * p.id) - 1
            WHEN n.node_type = 'Valve' AND EXISTS (
                SELECT FROM network.pipes AS q
                WHERE
                    q.asset_status = 'In Service'
                    AND q.id < p.id
                    AND n.id IN (q.start_node_id, q.end_node_id)
            ) THEN 2 * n.id + 1
            ELSE 2 * n.id
        END
    INTO start_vertex
    FROM network.pipes AS p
    INNER JOIN network.nodes AS n ON p.start_node_id = n.id
    WHERE p.id = isolate.pipe_id AND p.asset_status = 'In Service';

    IF start_vertex IS NOT NULL THEN
        -- The Isolation Segment: what stays connected to the break once every closable Valve
        -- is out of the graph (failed Valves stay in: they do not close).
        WITH segment AS (
            SELECT DISTINCT r.node
            FROM pgr_breadthfirstsearch(
                all_edges || format(' WHERE NOT closable OR valve_id = ANY(%L::bigint[])', failed),
                start_vertex,
                directed => FALSE
            ) AS r
        )

        SELECT
            coalesce(array_agg(e.id) FILTER (WHERE e.valve_id IS NULL AND s.node IS NOT NULL), '{}'),
            coalesce(array_agg(e.valve_id) FILTER (
                WHERE e.closable AND e.valve_id <> ALL(failed) AND (s.node IS NULL) <> (t.node IS NULL)
            ), '{}')
        INTO segment_pipes, valves
        FROM network.analysis_edges AS e
        LEFT JOIN segment AS s ON e.source = s.node
        LEFT JOIN segment AS t ON e.target = t.node;

        -- Supply is judged from the Source alone; a Reservoir is just a vertex on the way.
        SELECT coalesce(array_agg(2 * n.id), '{}') INTO sources
        FROM network.nodes AS n
        WHERE n.node_type = 'Source' AND n.asset_status = 'In Service';

        IF cardinality(sources) > 0 THEN
            WITH before AS (
                SELECT DISTINCT r.node
                FROM pgr_breadthfirstsearch(all_edges, sources, directed => FALSE) AS r
            ),

            after AS (
                SELECT DISTINCT r.node
                FROM pgr_breadthfirstsearch(
                    all_edges || format(
                        ' WHERE id <> ALL(%L::bigint[]) AND (valve_id IS NULL OR valve_id <> ALL(%L::bigint[]))',
                        segment_pipes, valves
                    ),
                    sources,
                    directed => FALSE
                ) AS r
            )

            SELECT coalesce(array_agg(e.id), '{}') INTO unsupplied
            FROM network.analysis_edges AS e
            WHERE
                e.valve_id IS NULL
                AND e.id <> ALL(segment_pipes)
                AND (e.source IN (SELECT node FROM before) OR e.target IN (SELECT node FROM before))
                AND e.source NOT IN (SELECT node FROM after)
                AND e.target NOT IN (SELECT node FROM after);
        END IF;
    END IF;

    RETURN jsonb_build_object(
        'pipe_id', pipe_id,
        'failed_valves', network.analysis_valves(failed),
        'valves', network.analysis_valves(valves),
        'isolated_pipes', network.analysis_pipes(segment_pipes),
        'unsupplied_pipes', network.analysis_pipes(unsupplied),
        'customers', network.analysis_customers(segment_pipes || unsupplied)
    );
END;
$$;

COMMENT ON FUNCTION network.isolate(bigint, bigint[]) IS
'Valve Isolation of a break on Pipe `pipe_id` with the Valves `failed_valve_ids` failing to
close (schema.md § Analysis semantics). Returns {pipe_id, failed_valves, valves (the closable
Valves bounding the Isolation Segment), isolated_pipes (the segment), unsupplied_pipes (Pipes
that were reachable from the Source and no longer are once those Valves are closed and the
segment is shut off), customers (Active and Temporarily Closed Customers on any of those
Pipes)}; Valves as network.analysis_valves(), Pipes as network.analysis_pipes(), Customers as
network.analysis_customers(). A Pipe that is not In Service gives empty lists. Raises
FEATURE_NOT_FOUND for an unknown Pipe.';

-- migrate:down
DROP FUNCTION network.isolate(bigint, bigint[]);
DROP FUNCTION network.analysis_customers(bigint[]);
DROP FUNCTION network.analysis_valves(bigint[]);
DROP FUNCTION network.analysis_pipes(bigint[]);
DROP VIEW network.analysis_edges;
