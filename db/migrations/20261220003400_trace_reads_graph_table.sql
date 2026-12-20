-- migrate:up
-- Issue 23: the trace reads the table network.analysis_edges (see
-- 20261220003200_analysis_edges_table.sql) instead of a graph built per call; it creates
-- nothing, so it is STABLE again. Its result is unchanged. Nothing builds a per-call graph
-- any more.

CREATE OR REPLACE FUNCTION network.trace(
    layer text, feature_id bigint, direction text
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    all_edges text := 'SELECT id, source, target, cost FROM network.analysis_edges';
    -- The vertices of the feature in network.analysis_edges (none if it is not In Service).
    ends bigint[];
    sources bigint[];
    path_pipes bigint[] := '{}';
    path_nodes bigint[] := '{}';
BEGIN
    IF layer NOT IN ('pipes', 'nodes') OR direction NOT IN ('upstream', 'downstream') THEN
        RAISE EXCEPTION 'trace: layer must be pipes or nodes, direction upstream or downstream'
            USING ERRCODE = 'invalid_parameter_value';
    END IF;
    IF layer = 'pipes' THEN
        IF NOT EXISTS (SELECT FROM network.pipes AS p WHERE p.id = feature_id) THEN
            PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Pipe %s', feature_id));
        END IF;
        SELECT ARRAY[e.source, e.target] INTO ends
        FROM network.analysis_edges AS e
        WHERE e.id = feature_id;
    ELSE
        IF NOT EXISTS (SELECT FROM network.nodes AS n WHERE n.id = feature_id) THEN
            PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Node %s', feature_id));
        END IF;
        SELECT ARRAY[2 * n.id, 2 * n.id + 1] INTO ends
        FROM network.nodes AS n
        WHERE n.id = feature_id AND n.asset_status = 'In Service';
    END IF;

    -- Supply is judged from the Source alone; a Reservoir is just a vertex on the way.
    SELECT coalesce(array_agg(2 * n.id), '{}') INTO sources
    FROM network.nodes AS n
    WHERE
        n.node_type = 'Source'
        AND n.asset_status = 'In Service';

    IF ends IS NULL OR cardinality(sources) = 0 THEN
        NULL;
    ELSIF direction = 'downstream' THEN
        -- What the Source reaches with the feature in place, and once it is removed.
        -- A Source with no edge left is not in a search's result, so it is added (unless it is
        -- the Node removed).
        WITH before AS (
            SELECT r.node
            FROM pgr_breadthfirstsearch(all_edges, sources, directed => FALSE) AS r
            UNION
            SELECT unnest(sources)
        ),

        after AS (
            SELECT r.node
            FROM pgr_breadthfirstsearch(
                all_edges || CASE
                    WHEN layer = 'pipes' THEN format(' WHERE id <> %s', feature_id)
                    ELSE format(
                        ' WHERE source <> ALL(%1$L::bigint[]) AND target <> ALL(%1$L::bigint[])',
                        ends
                    )
                END,
                sources,
                directed => FALSE
            ) AS r
            UNION
            SELECT s.vertex FROM unnest(sources) AS s (vertex) WHERE s.vertex <> ALL(ends)
        ),

        -- A Node is cut off when none of its vertices is reached any more (a Valve has two).
        lost_nodes AS (
            SELECT node / 2 AS id FROM before WHERE node >= 0
            EXCEPT
            SELECT node / 2 AS id FROM after WHERE node >= 0
        )

        SELECT
            (
                SELECT coalesce(array_agg(e.id), '{}')
                FROM network.analysis_edges AS e
                WHERE
                    e.valve_id IS NULL
                    AND (layer <> 'pipes' OR e.id <> feature_id)
                    AND (
                        e.source IN (SELECT node FROM before)
                        OR e.target IN (SELECT node FROM before)
                    )
                    AND e.source NOT IN (SELECT node FROM after)
                    AND e.target NOT IN (SELECT node FROM after)
            ),
            (
                SELECT coalesce(array_agg(n.id ORDER BY n.asset_code), '{}')
                FROM lost_nodes AS l
                INNER JOIN network.nodes AS n ON l.id = n.id
                WHERE layer <> 'nodes' OR n.id <> feature_id
            )
        INTO path_pipes, path_nodes;
    ELSE
        -- The shortest path from each Source to the nearer end of the feature (pgr_dijkstra
        -- gives one path per Source and end; the terminal row of a path is its end vertex).
        WITH routes AS (
            SELECT r.seq, r.start_vid, r.end_vid, r.node, r.edge, r.agg_cost
            FROM pgr_dijkstra(all_edges, sources, ends, directed => FALSE) AS r
        ),

        nearest AS (
            SELECT DISTINCT ON (r.start_vid) r.start_vid, r.end_vid, r.agg_cost
            FROM routes AS r
            WHERE r.node = r.end_vid
            ORDER BY r.start_vid, r.agg_cost, r.end_vid
        ),

        steps AS (
            SELECT r.node, r.edge, row_number() OVER (ORDER BY b.agg_cost, b.start_vid, r.seq) AS step
            FROM routes AS r
            INNER JOIN nearest AS b ON r.start_vid = b.start_vid AND r.end_vid = b.end_vid
        )

        SELECT
            (SELECT coalesce(array_agg(DISTINCT s.edge), '{}') FROM steps AS s WHERE s.edge > 0),
            (
                SELECT coalesce(array_agg(v.id ORDER BY v.step), '{}')
                FROM (
                    SELECT s.node / 2 AS id, min(s.step) AS step
                    FROM steps AS s
                    WHERE s.node >= 0
                    GROUP BY s.node / 2
                ) AS v
            )
        INTO path_pipes, path_nodes;

        -- A traced Pipe is on its own path, and the path ends at its far end.
        IF layer = 'pipes' AND cardinality(path_nodes) > 0 THEN
            path_pipes := path_pipes || feature_id;
            SELECT path_nodes || coalesce(array_agg(e.node_id ORDER BY e.at_end), '{}')
            INTO path_nodes
            FROM network.pipes AS p
            CROSS JOIN LATERAL (VALUES (0, p.start_node_id), (1, p.end_node_id)) AS e (at_end, node_id)
            WHERE p.id = feature_id AND e.node_id <> ALL(path_nodes);
        END IF;
    END IF;

    RETURN jsonb_build_object(
        'feature', jsonb_build_object('layer', layer, 'id', feature_id),
        'direction', direction,
        'pipes', network.analysis_pipes(path_pipes),
        'nodes', network.analysis_nodes(path_nodes)
    );
END;
$$;


DROP FUNCTION network.build_analysis_graph();

-- migrate:down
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

CREATE OR REPLACE FUNCTION network.trace(
    layer text, feature_id bigint, direction text
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    all_edges text := 'SELECT id, source, target, cost FROM pg_temp.analysis_graph';
    -- The vertices of the feature in pg_temp.analysis_graph (none if it is not In Service).
    ends bigint[];
    sources bigint[];
    path_pipes bigint[] := '{}';
    path_nodes bigint[] := '{}';
BEGIN
    PERFORM network.build_analysis_graph();
    IF layer NOT IN ('pipes', 'nodes') OR direction NOT IN ('upstream', 'downstream') THEN
        RAISE EXCEPTION 'trace: layer must be pipes or nodes, direction upstream or downstream'
            USING ERRCODE = 'invalid_parameter_value';
    END IF;
    IF layer = 'pipes' THEN
        IF NOT EXISTS (SELECT FROM network.pipes AS p WHERE p.id = feature_id) THEN
            PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Pipe %s', feature_id));
        END IF;
        SELECT ARRAY[e.source, e.target] INTO ends
        FROM pg_temp.analysis_graph AS e
        WHERE e.id = feature_id;
    ELSE
        IF NOT EXISTS (SELECT FROM network.nodes AS n WHERE n.id = feature_id) THEN
            PERFORM network.reject('FEATURE_NOT_FOUND', format('there is no Node %s', feature_id));
        END IF;
        SELECT ARRAY[2 * n.id, 2 * n.id + 1] INTO ends
        FROM network.nodes AS n
        WHERE n.id = feature_id AND n.asset_status = 'In Service';
    END IF;

    -- Supply is judged from the Source alone; a Reservoir is just a vertex on the way.
    SELECT coalesce(array_agg(2 * n.id), '{}') INTO sources
    FROM network.nodes AS n
    WHERE
        n.node_type = 'Source'
        AND n.asset_status = 'In Service';

    IF ends IS NULL OR cardinality(sources) = 0 THEN
        NULL;
    ELSIF direction = 'downstream' THEN
        -- What the Source reaches with the feature in place, and once it is removed.
        -- A Source with no edge left is not in a search's result, so it is added (unless it is
        -- the Node removed).
        WITH before AS (
            SELECT r.node
            FROM pgr_breadthfirstsearch(all_edges, sources, directed => FALSE) AS r
            UNION
            SELECT unnest(sources)
        ),

        after AS (
            SELECT r.node
            FROM pgr_breadthfirstsearch(
                all_edges || CASE
                    WHEN layer = 'pipes' THEN format(' WHERE id <> %s', feature_id)
                    ELSE format(
                        ' WHERE source <> ALL(%1$L::bigint[]) AND target <> ALL(%1$L::bigint[])',
                        ends
                    )
                END,
                sources,
                directed => FALSE
            ) AS r
            UNION
            SELECT s.vertex FROM unnest(sources) AS s (vertex) WHERE s.vertex <> ALL(ends)
        ),

        -- A Node is cut off when none of its vertices is reached any more (a Valve has two).
        lost_nodes AS (
            SELECT node / 2 AS id FROM before WHERE node >= 0
            EXCEPT
            SELECT node / 2 AS id FROM after WHERE node >= 0
        )

        SELECT
            (
                SELECT coalesce(array_agg(e.id), '{}')
                FROM pg_temp.analysis_graph AS e
                WHERE
                    e.valve_id IS NULL
                    AND (layer <> 'pipes' OR e.id <> feature_id)
                    AND (
                        e.source IN (SELECT node FROM before)
                        OR e.target IN (SELECT node FROM before)
                    )
                    AND e.source NOT IN (SELECT node FROM after)
                    AND e.target NOT IN (SELECT node FROM after)
            ),
            (
                SELECT coalesce(array_agg(n.id ORDER BY n.asset_code), '{}')
                FROM lost_nodes AS l
                INNER JOIN network.nodes AS n ON l.id = n.id
                WHERE layer <> 'nodes' OR n.id <> feature_id
            )
        INTO path_pipes, path_nodes;
    ELSE
        -- The shortest path from each Source to the nearer end of the feature (pgr_dijkstra
        -- gives one path per Source and end; the terminal row of a path is its end vertex).
        WITH routes AS (
            SELECT r.seq, r.start_vid, r.end_vid, r.node, r.edge, r.agg_cost
            FROM pgr_dijkstra(all_edges, sources, ends, directed => FALSE) AS r
        ),

        nearest AS (
            SELECT DISTINCT ON (r.start_vid) r.start_vid, r.end_vid, r.agg_cost
            FROM routes AS r
            WHERE r.node = r.end_vid
            ORDER BY r.start_vid, r.agg_cost, r.end_vid
        ),

        steps AS (
            SELECT r.node, r.edge, row_number() OVER (ORDER BY b.agg_cost, b.start_vid, r.seq) AS step
            FROM routes AS r
            INNER JOIN nearest AS b ON r.start_vid = b.start_vid AND r.end_vid = b.end_vid
        )

        SELECT
            (SELECT coalesce(array_agg(DISTINCT s.edge), '{}') FROM steps AS s WHERE s.edge > 0),
            (
                SELECT coalesce(array_agg(v.id ORDER BY v.step), '{}')
                FROM (
                    SELECT s.node / 2 AS id, min(s.step) AS step
                    FROM steps AS s
                    WHERE s.node >= 0
                    GROUP BY s.node / 2
                ) AS v
            )
        INTO path_pipes, path_nodes;

        -- A traced Pipe is on its own path, and the path ends at its far end.
        IF layer = 'pipes' AND cardinality(path_nodes) > 0 THEN
            path_pipes := path_pipes || feature_id;
            SELECT path_nodes || coalesce(array_agg(e.node_id ORDER BY e.at_end), '{}')
            INTO path_nodes
            FROM network.pipes AS p
            CROSS JOIN LATERAL (VALUES (0, p.start_node_id), (1, p.end_node_id)) AS e (at_end, node_id)
            WHERE p.id = feature_id AND e.node_id <> ALL(path_nodes);
        END IF;
    END IF;

    RETURN jsonb_build_object(
        'feature', jsonb_build_object('layer', layer, 'id', feature_id),
        'direction', direction,
        'pipes', network.analysis_pipes(path_pipes),
        'nodes', network.analysis_nodes(path_nodes)
    );
END;
$$;
