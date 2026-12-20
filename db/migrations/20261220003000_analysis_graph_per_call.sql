-- migrate:up
-- S17: Valve Isolation and trace at city scale. Both read network.analysis_edges several times
-- per call (each breadth-first search, then the joins), and the view costs ~0.8 s at city
-- scale (128k Pipes) on every read. Now each call builds the graph once, into a temporary
-- table dropped at commit, and reads that. Both functions become VOLATILE (they create the
-- table); what they return is unchanged.

CREATE FUNCTION network.build_analysis_graph() RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
BEGIN
    DROP TABLE IF EXISTS pg_temp.analysis_graph;
    CREATE TEMPORARY TABLE analysis_graph ON COMMIT DROP AS
    SELECT e.id, e.source, e.target, e.cost, e.valve_id, e.closable
    FROM network.analysis_edges AS e;
END;
$$;

COMMENT ON FUNCTION network.build_analysis_graph() IS
'Builds pg_temp.analysis_graph, network.analysis_edges as of now, for one Valve Isolation or
trace call (dropped at commit; a second call in the transaction rebuilds it).';

CREATE OR REPLACE FUNCTION network.isolate(pipe_id bigint, failed_valve_ids bigint[]) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    failed bigint[] := coalesce(failed_valve_ids, '{}');
    all_edges text := 'SELECT id, source, target, cost FROM pg_temp.analysis_graph';
    start_vertex bigint;
    sources bigint[];
    segment_pipes bigint[] := '{}';
    valves bigint[] := '{}';
    unsupplied bigint[] := '{}';
BEGIN
    PERFORM network.build_analysis_graph();
    IF NOT EXISTS (SELECT FROM network.pipes AS p WHERE p.id = isolate.pipe_id) THEN
        PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Pipe %s', pipe_id));
    END IF;
    -- The vertex of the Pipe's start as pg_temp.analysis_graph numbers it, found without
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
        FROM pg_temp.analysis_graph AS e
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
            FROM pg_temp.analysis_graph AS e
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

-- migrate:down
CREATE OR REPLACE FUNCTION network.isolate(pipe_id bigint, failed_valve_ids bigint[]) RETURNS jsonb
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

DROP FUNCTION network.build_analysis_graph();
