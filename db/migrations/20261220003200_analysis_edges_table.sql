-- migrate:up
-- Issue 23: the analysis graph is precomputed. network.analysis_edges becomes a table that
-- statement-level triggers on pipes and nodes keep current, so no Valve Isolation, trace or
-- Validation Report call builds the graph (at city scale that cost ~1.0 s per call, see
-- docs/spec/perf-results.md). The S10 view stays as network.analysis_edges_derived: it is the
-- definition the table must equal, and the full refresh after a Load reads it.
--
-- What one edge depends on: a Pipe edge on the Pipe and on its two end Nodes, where a Valve's
-- side numbering depends on every In Service Pipe on that Valve; a valve edge on the Valve and
-- on how many In Service Pipes it has. So a write recomputes the edges of every Pipe on each
-- Node it touches (the old and new end Nodes of a written Pipe, a written Node) and the valve
-- edges of those Nodes. One advisory lock serialises the refreshes until commit: two
-- transactions writing Pipes on the same Node would otherwise each recompute that Node's edges
-- without seeing the other's write.

ALTER VIEW network.analysis_edges RENAME TO analysis_edges_derived;

COMMENT ON VIEW network.analysis_edges_derived IS
'The analysis graph (schema.md § Analysis semantics) derived from the Pipes and Nodes as they
are now: In Service Pipes (id = Pipe id, cost = length in m) and the valve edges of open In
Service Valves (id = -Valve id, cost 0, valve_id set; closable = Gate or Butterfly and
Operable). Vertex 2n is Node n; a Valve''s second side is 2n + 1. Undirected. Slow at city
scale: read the table network.analysis_edges, which always equals it.';

CREATE TABLE network.analysis_edges (
    id bigint PRIMARY KEY,
    source bigint NOT NULL,
    target bigint NOT NULL,
    cost double precision NOT NULL,
    valve_id bigint,
    closable boolean NOT NULL
);

COMMENT ON TABLE network.analysis_edges IS
'The analysis graph as pgRouting edges, kept equal to network.analysis_edges_derived by the
triggers on pipes and nodes (and refreshed in full by the Load). Read-only for every client.';

INSERT INTO network.analysis_edges (id, source, target, cost, valve_id, closable)
SELECT
    d.id,
    d.source,
    d.target,
    d.cost,
    d.valve_id,
    d.closable
FROM network.analysis_edges_derived AS d;

-- The edges of every Pipe on the Nodes `node_ids` and the valve edges of those Nodes, as
-- network.analysis_edges_derived gives them, reading only the Pipes on the Nodes concerned.
CREATE FUNCTION network.analysis_edges_at(node_ids bigint[])
RETURNS SETOF network.analysis_edges
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    WITH hit AS (
        SELECT p.id, p.start_node_id, p.end_node_id
        FROM network.pipes AS p
        WHERE p.start_node_id = ANY(node_ids) AND p.asset_status = 'In Service'
        UNION
        SELECT p.id, p.start_node_id, p.end_node_id
        FROM network.pipes AS p
        WHERE p.end_node_id = ANY(node_ids) AND p.asset_status = 'In Service'
    ),

    -- The Nodes whose sides number the hit Pipes' ends: the touched Nodes and the far ends.
    near AS (
        SELECT unnest(node_ids) AS id
        UNION
        SELECT h.start_node_id FROM hit AS h
        UNION
        SELECT h.end_node_id FROM hit AS h
    ),

    ends AS (
        SELECT
            e.pipe_id,
            e.at_end,
            n.id AS node_id,
            n.node_type,
            n.asset_status,
            n.valve_kind,
            n.normal_position,
            n.operable,
            row_number() OVER (PARTITION BY n.id ORDER BY e.pipe_id, e.at_end) AS side,
            count(*) OVER (PARTITION BY n.id) AS degree
        FROM near
        INNER JOIN network.nodes AS n ON near.id = n.id
        CROSS JOIN LATERAL (
            SELECT
                p.id AS pipe_id,
                0 AS at_end
            FROM network.pipes AS p
            WHERE p.start_node_id = n.id AND p.asset_status = 'In Service'
            UNION ALL
            SELECT
                p.id AS pipe_id,
                1 AS at_end
            FROM network.pipes AS p
            WHERE p.end_node_id = n.id AND p.asset_status = 'In Service'
        ) AS e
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
    INNER JOIN hit AS h ON v.pipe_id = h.id
    INNER JOIN network.pipes AS p ON h.id = p.id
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
        e.node_id = ANY(node_ids)
        AND e.node_type = 'Valve'
        AND e.asset_status = 'In Service'
        AND e.normal_position = 'Open'
        AND e.degree = 2
        AND e.side = 1;
$$;

COMMENT ON FUNCTION network.analysis_edges_at(bigint[]) IS
'The rows network.analysis_edges_derived holds for the In Service Pipes on the Nodes `node_ids`
and for the valve edges of those Nodes. Raises no rule codes.';

-- SECURITY DEFINER: the triggers run as the writer, and no client may write the graph
-- directly (an editor has SELECT only), so the refresh runs as the owner.
CREATE FUNCTION network.refresh_analysis_edges(node_ids bigint[], pipe_ids bigint[])
RETURNS void
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    hit bigint[];
BEGIN
    IF cardinality(node_ids) = 0 AND cardinality(pipe_ids) = 0 THEN
        RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock('network.analysis_edges'::regclass::oid::bigint);
    -- Every Pipe on a touched Node, whatever its status: one that left service loses its edge.
    SELECT coalesce(array_agg(p.id), '{}') INTO hit
    FROM (
        SELECT q.id FROM network.pipes AS q WHERE q.start_node_id = ANY(node_ids)
        UNION
        SELECT q.id FROM network.pipes AS q WHERE q.end_node_id = ANY(node_ids)
    ) AS p;
    DELETE FROM network.analysis_edges AS e
    WHERE
        e.id = ANY(hit || pipe_ids)
        OR e.id = ANY(ARRAY(SELECT -n.id FROM unnest(node_ids) AS n (id)));
    INSERT INTO network.analysis_edges (id, source, target, cost, valve_id, closable)
    SELECT a.id, a.source, a.target, a.cost, a.valve_id, a.closable
    FROM network.analysis_edges_at(node_ids) AS a;
END;
$$;

COMMENT ON FUNCTION network.refresh_analysis_edges(bigint[], bigint[]) IS
'Recomputes the rows of network.analysis_edges for the Nodes `node_ids` (their valve edges and
the edges of every Pipe on them) and drops the edges of the Pipes `pipe_ids` that are gone.
Holds the graph''s advisory lock until commit. Called by the triggers; raises no rule codes.';

-- SECURITY DEFINER for the same reason as network.refresh_analysis_edges(bigint[], bigint[]).
CREATE FUNCTION network.refresh_analysis_edges() RETURNS void
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock('network.analysis_edges'::regclass::oid::bigint);
    DELETE FROM network.analysis_edges;
    INSERT INTO network.analysis_edges (id, source, target, cost, valve_id, closable)
    SELECT d.id, d.source, d.target, d.cost, d.valve_id, d.closable
    FROM network.analysis_edges_derived AS d;
END;
$$;

COMMENT ON FUNCTION network.refresh_analysis_edges() IS
'Rebuilds network.analysis_edges in full from network.analysis_edges_derived (after a Load or a
TRUNCATE). Holds the graph''s advisory lock until commit. Raises no rule codes.';

-- One trigger function for every statement trigger below: it collects the Nodes the statement
-- touched from the transition tables. A Node that is inserted has no Pipe yet, so it has no
-- edge; Node columns other than those below change no edge.
CREATE FUNCTION network.analysis_edges_upkeep() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    node_ids bigint[] := '{}';
    pipe_ids bigint[] := '{}';
BEGIN
    -- The Load defers the upkeep and refreshes in full at its end. Any session may set a custom
    -- setting, so the role is checked here, as for app.skip_audit.
    IF current_setting('app.defer_analysis_edges', true) = 'on' THEN
        IF pg_has_role(current_user, 'network_loader', 'MEMBER') THEN
            RETURN NULL;
        END IF;
        RAISE EXCEPTION USING
            ERRCODE = 'insufficient_privilege',
            MESSAGE = 'only network_loader may defer the analysis graph (app.defer_analysis_edges)';
    END IF;

    IF TG_OP = 'TRUNCATE' THEN
        PERFORM network.refresh_analysis_edges();
        RETURN NULL;
    END IF;

    IF TG_TABLE_NAME = 'pipes' THEN
        IF TG_OP = 'INSERT' THEN
            SELECT array_agg(DISTINCT e.node_id), array_agg(DISTINCT e.pipe_id)
            INTO node_ids, pipe_ids
            FROM new_rows AS p
            CROSS JOIN LATERAL (
                VALUES (p.id, p.start_node_id), (p.id, p.end_node_id)
            ) AS e (pipe_id, node_id);
        ELSIF TG_OP = 'DELETE' THEN
            SELECT array_agg(DISTINCT e.node_id), array_agg(DISTINCT e.pipe_id)
            INTO node_ids, pipe_ids
            FROM old_rows AS p
            CROSS JOIN LATERAL (
                VALUES (p.id, p.start_node_id), (p.id, p.end_node_id)
            ) AS e (pipe_id, node_id);
        ELSE
            SELECT array_agg(DISTINCT e.node_id), array_agg(DISTINCT e.pipe_id)
            INTO node_ids, pipe_ids
            FROM old_rows AS o
            INNER JOIN new_rows AS p ON o.id = p.id
            CROSS JOIN LATERAL (
                VALUES
                (o.id, o.start_node_id), (o.id, o.end_node_id),
                (p.id, p.start_node_id), (p.id, p.end_node_id)
            ) AS e (pipe_id, node_id)
            WHERE
                (o.start_node_id, o.end_node_id, o.asset_status, o.length_m)
                IS DISTINCT FROM (p.start_node_id, p.end_node_id, p.asset_status, p.length_m);
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT array_agg(o.id) INTO node_ids FROM old_rows AS o;
    ELSE
        SELECT array_agg(p.id) INTO node_ids
        FROM old_rows AS o
        INNER JOIN new_rows AS p ON o.id = p.id
        WHERE
            (o.node_type, o.asset_status, o.valve_kind, o.normal_position, o.operable)
            IS DISTINCT FROM (p.node_type, p.asset_status, p.valve_kind, p.normal_position, p.operable);
    END IF;

    PERFORM network.refresh_analysis_edges(
        coalesce(node_ids, '{}'), coalesce(pipe_ids, '{}')
    );
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION network.analysis_edges_upkeep() IS
'AFTER statement trigger on pipes and nodes: refreshes the rows of network.analysis_edges the
statement touched (in full after a TRUNCATE). Skipped while app.defer_analysis_edges = on for
network_loader (the Load refreshes in full); any other role setting it is rejected with
insufficient_privilege.';

CREATE TRIGGER pipes_analysis_edges_insert
AFTER INSERT ON network.pipes
REFERENCING NEW TABLE AS new_rows
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER pipes_analysis_edges_update
AFTER UPDATE ON network.pipes
REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER pipes_analysis_edges_delete
AFTER DELETE ON network.pipes
REFERENCING OLD TABLE AS old_rows
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER pipes_analysis_edges_truncate
AFTER TRUNCATE ON network.pipes
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER nodes_analysis_edges_update
AFTER UPDATE ON network.nodes
REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER nodes_analysis_edges_delete
AFTER DELETE ON network.nodes
REFERENCING OLD TABLE AS old_rows
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

CREATE TRIGGER nodes_analysis_edges_truncate
AFTER TRUNCATE ON network.nodes
FOR EACH STATEMENT EXECUTE FUNCTION network.analysis_edges_upkeep();

-- Read-only for clients (the default privileges grant SELECT on new tables; revoke the rest
-- explicitly in case a broader grant exists).
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON network.analysis_edges
FROM public, network_viewer, network_editor, network_loader;
GRANT SELECT ON network.analysis_edges TO network_viewer, network_editor;
GRANT EXECUTE ON FUNCTION network.analysis_edges_at(bigint[]) TO network_viewer, network_editor;
REVOKE EXECUTE ON FUNCTION network.refresh_analysis_edges(bigint[], bigint[]) FROM public;
REVOKE EXECUTE ON FUNCTION network.refresh_analysis_edges() FROM public;
GRANT EXECUTE ON FUNCTION network.refresh_analysis_edges(bigint[], bigint[]) TO network_editor;
GRANT EXECUTE ON FUNCTION network.refresh_analysis_edges() TO network_editor;

-- The Load defers the upkeep while it inserts row by row, then refreshes the graph in full.
CREATE OR REPLACE FUNCTION network.load_from_staging(source text, replace boolean)
RETURNS TABLE (layer text, features bigint)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
BEGIN
    -- No other writer for the whole Load: the empty check holds until commit.
    LOCK TABLE network.golongan_tarif, network.zones, network.nodes, network.pipes,
    network.customers IN EXCLUSIVE MODE;
    IF replace THEN
        -- The Edit History goes with the features it describes (dummy-data.md § Load).
        TRUNCATE network.customers, network.pipes, network.nodes, network.zones,
        network.audit_log, network.audit_tx;
    ELSIF EXISTS (SELECT FROM network.zones)
        OR EXISTS (SELECT FROM network.nodes)
        OR EXISTS (SELECT FROM network.pipes)
        OR EXISTS (SELECT FROM network.customers) THEN
        PERFORM network.reject(
            'NETWORK_NOT_EMPTY', 'the network already has data: a Load needs --replace'
        );
    END IF;

    INSERT INTO network.audit_tx (txid, actor, operation, source)
    VALUES (
        pg_current_xact_id()::text::bigint,
        coalesce(nullif(current_setting('app.user', true), ''), current_user),
        'load',
        load_from_staging.source
    );
    PERFORM set_config('app.skip_audit', 'on', true);
    PERFORM set_config('app.defer_analysis_edges', 'on', true);

    PERFORM network.load_sequences(replace);
    PERFORM network.load_lookups();
    PERFORM network.load_nodes();
    PERFORM network.load_pipes();
    PERFORM network.load_customers();

    PERFORM set_config('app.defer_analysis_edges', '', true);
    PERFORM network.refresh_analysis_edges();
    PERFORM set_config('app.skip_audit', '', true);
    RETURN QUERY
    SELECT 'golongan_tarif', count(*) FROM network.golongan_tarif
    UNION ALL SELECT 'zones', count(*) FROM network.zones
    UNION ALL SELECT 'nodes', count(*) FROM network.nodes
    UNION ALL SELECT 'pipes', count(*) FROM network.pipes
    UNION ALL SELECT 'customers', count(*) FROM network.customers;
END;
$$;

COMMENT ON FUNCTION network.load_from_staging(text, boolean) IS
'The Load (dummy-data.md § Load): inserts the staging rows into network in dependency order
(Golongan Tarif, Zones, Nodes, Pipes, Customers) through every integrity trigger, in the
calling transaction, then rebuilds network.analysis_edges in full. One audit_tx (operation load,
source = `source`, e.g. file name + SHA-256), no per-row audit, every feature at version 1.
Returns the feature count per table. Raises: every rule code of the triggers, plus
INVALID_ASSET_CODE, ASSET_CODE_TAKEN, NOMOR_SAMBUNGAN_MISSING and NOMOR_SAMBUNGAN_TAKEN; the
MESSAGE names the staging row (table, fid, code).';

-- migrate:down
CREATE OR REPLACE FUNCTION network.load_from_staging(source text, replace boolean)
RETURNS TABLE (layer text, features bigint)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
BEGIN
    -- No other writer for the whole Load: the empty check holds until commit.
    LOCK TABLE network.golongan_tarif, network.zones, network.nodes, network.pipes,
    network.customers IN EXCLUSIVE MODE;
    IF replace THEN
        -- The Edit History goes with the features it describes (dummy-data.md § Load).
        TRUNCATE network.customers, network.pipes, network.nodes, network.zones,
        network.audit_log, network.audit_tx;
    ELSIF EXISTS (SELECT FROM network.zones)
        OR EXISTS (SELECT FROM network.nodes)
        OR EXISTS (SELECT FROM network.pipes)
        OR EXISTS (SELECT FROM network.customers) THEN
        PERFORM network.reject(
            'NETWORK_NOT_EMPTY', 'the network already has data: a Load needs --replace'
        );
    END IF;

    INSERT INTO network.audit_tx (txid, actor, operation, source)
    VALUES (
        pg_current_xact_id()::text::bigint,
        coalesce(nullif(current_setting('app.user', true), ''), current_user),
        'load',
        load_from_staging.source
    );
    PERFORM set_config('app.skip_audit', 'on', true);

    PERFORM network.load_sequences(replace);
    PERFORM network.load_lookups();
    PERFORM network.load_nodes();
    PERFORM network.load_pipes();
    PERFORM network.load_customers();

    PERFORM set_config('app.skip_audit', '', true);
    RETURN QUERY
    SELECT 'golongan_tarif', count(*) FROM network.golongan_tarif
    UNION ALL SELECT 'zones', count(*) FROM network.zones
    UNION ALL SELECT 'nodes', count(*) FROM network.nodes
    UNION ALL SELECT 'pipes', count(*) FROM network.pipes
    UNION ALL SELECT 'customers', count(*) FROM network.customers;
END;
$$;

COMMENT ON FUNCTION network.load_from_staging(text, boolean) IS
'The Load (dummy-data.md § Load): inserts the staging rows into network in dependency order
(Golongan Tarif, Zones, Nodes, Pipes, Customers) through every integrity trigger, in the
calling transaction. One audit_tx (operation load, source = `source`, e.g. file name + SHA-256),
no per-row audit, every feature at version 1. Returns the feature count per table.
Raises: every rule code of the triggers, plus INVALID_ASSET_CODE, ASSET_CODE_TAKEN,
NOMOR_SAMBUNGAN_MISSING and NOMOR_SAMBUNGAN_TAKEN; the MESSAGE names the staging row (table, fid, code).';

DROP TRIGGER pipes_analysis_edges_insert ON network.pipes;
DROP TRIGGER pipes_analysis_edges_update ON network.pipes;
DROP TRIGGER pipes_analysis_edges_delete ON network.pipes;
DROP TRIGGER pipes_analysis_edges_truncate ON network.pipes;
DROP TRIGGER nodes_analysis_edges_update ON network.nodes;
DROP TRIGGER nodes_analysis_edges_delete ON network.nodes;
DROP TRIGGER nodes_analysis_edges_truncate ON network.nodes;
DROP FUNCTION network.analysis_edges_upkeep();
DROP FUNCTION network.refresh_analysis_edges();
DROP FUNCTION network.refresh_analysis_edges(bigint[], bigint[]);
DROP FUNCTION network.analysis_edges_at(bigint[]);
DROP TABLE network.analysis_edges;
ALTER VIEW network.analysis_edges_derived RENAME TO analysis_edges;

COMMENT ON VIEW network.analysis_edges IS
'The analysis graph (schema.md § Analysis semantics) as pgRouting edges: In Service Pipes
(id = Pipe id, cost = length in m) and the valve edges of open In Service Valves (id = -Valve
id, cost 0, valve_id set; closable = Gate or Butterfly and Operable). Vertex 2n is Node n; a
Valve''s second side is 2n + 1. Undirected: hydraulic flow direction is ignored.';
