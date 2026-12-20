-- migrate:up
-- Code review S2: one lock order for every network write, so two overlapping edits queue
-- instead of deadlocking (40P01). Since issue 23 the statement triggers refresh the analysis
-- graph under its advisory lock, taken after the edit functions had locked their rows: editor A
-- held a Node and waited for the graph lock while editor B held the graph lock and waited for
-- that Node. Now the graph lock comes first: the edit functions take it before their row locks
-- (network.lock_pipe/lock_node/lock_customer and move_customers_to_nearest), a BEFORE statement
-- trigger takes it for any other write to nodes, pipes or customers (QGIS, DBeaver), and the
-- Load takes it before its table locks. Writes to the network therefore run one at a time; a
-- later one then meets rule 11 (STALE_VERSION, FEATURE_NOT_FOUND) instead of a deadlock.

CREATE FUNCTION network.lock_graph() RETURNS void
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    -- The key network.refresh_analysis_edges() takes: re-entrant within a transaction.
    SELECT pg_advisory_xact_lock('network.analysis_edges'::regclass::oid::bigint);
$$;

COMMENT ON FUNCTION network.lock_graph() IS
'Takes the analysis graph''s advisory lock until commit. Every network write takes it before
any row lock (schema.md rule 11), so concurrent writes queue rather than deadlock. Raises no
rule codes.';

-- A write's first statement on nodes, pipes or customers takes the graph lock before its rows.
-- The Load holds it already and inserts one row per statement, so it is skipped then
-- (analysis_edges_upkeep() rejects any other role deferring the graph).
CREATE FUNCTION network.lock_graph_before_write() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    IF current_setting('app.defer_analysis_edges', true) IS DISTINCT FROM 'on' THEN
        PERFORM network.lock_graph();
    END IF;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION network.lock_graph_before_write() IS
'BEFORE statement trigger on nodes, pipes and customers: network.lock_graph() before the
statement locks any row (skipped while the Load defers the graph). Raises no rule codes.';

CREATE TRIGGER nodes_lock_graph
BEFORE INSERT OR UPDATE OR DELETE ON network.nodes
FOR EACH STATEMENT EXECUTE FUNCTION network.lock_graph_before_write();

CREATE TRIGGER pipes_lock_graph
BEFORE INSERT OR UPDATE OR DELETE ON network.pipes
FOR EACH STATEMENT EXECUTE FUNCTION network.lock_graph_before_write();

CREATE TRIGGER customers_lock_graph
BEFORE INSERT OR UPDATE OR DELETE ON network.customers
FOR EACH STATEMENT EXECUTE FUNCTION network.lock_graph_before_write();

-- Rule 11's row locks, and the move-to-nearest fix's, now come after the graph lock.
CREATE OR REPLACE FUNCTION network.lock_pipe(pipe_id bigint, pipe_version integer) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    PERFORM network.lock_graph();
    SELECT p.version INTO current_version FROM network.pipes AS p WHERE p.id = pipe_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Pipe %s no longer exists', pipe_id), ARRAY[pipe_id]
        );
    END IF;
    IF current_version <> pipe_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format('Pipe %s has changed (version %s, not %s)', pipe_id, current_version, pipe_version),
            ARRAY[pipe_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.lock_node(node_id bigint, node_version integer) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    PERFORM network.lock_graph();
    SELECT n.version INTO current_version FROM network.nodes AS n WHERE n.id = node_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Node %s no longer exists', node_id), ARRAY[node_id]
        );
    END IF;
    IF current_version <> node_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format('Node %s has changed (version %s, not %s)', node_id, current_version, node_version),
            ARRAY[node_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.lock_customer(
    customer_id bigint, customer_version integer
) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    PERFORM network.lock_graph();
    SELECT c.version INTO current_version
    FROM network.customers AS c WHERE c.id = customer_id
    FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND',
            format('Customer %s no longer exists', customer_id),
            ARRAY[customer_id]
        );
    END IF;
    IF current_version <> customer_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format(
                'Customer %s has changed (version %s, not %s)',
                customer_id, current_version, customer_version
            ),
            ARRAY[customer_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.move_customers_to_nearest(pipe_id bigint) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    -- [{customer_id, to_pipe_id, distance_m}]: where each Customer goes.
    plan jsonb;
    too_far bigint[];
    too_far_codes text;
    moved_ids bigint[];
    moved jsonb;
BEGIN
    PERFORM set_config('app.operation', 'move-customers', true);
    PERFORM network.lock_graph();
    PERFORM FROM network.pipes AS p WHERE p.id = move_customers_to_nearest.pipe_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Pipe %s no longer exists', pipe_id), ARRAY[pipe_id]
        );
    END IF;
    PERFORM FROM network.customers AS c
    WHERE c.pipe_id = move_customers_to_nearest.pipe_id
    ORDER BY c.id
    FOR UPDATE;

    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'customer_id', c.id, 'to_pipe_id', nearest.pipe_id, 'distance_m', nearest.distance_m
    )), '[]')
    INTO plan
    FROM network.customers AS c
    LEFT JOIN LATERAL network.nearest_pipe(c.geom, c.pipe_id) AS nearest ON true
    WHERE c.pipe_id = move_customers_to_nearest.pipe_id;

    SELECT
        array_agg(c.id ORDER BY c.nomor_sambungan),
        string_agg(c.nomor_sambungan, ', ' ORDER BY c.nomor_sambungan)
    INTO too_far, too_far_codes
    FROM jsonb_to_recordset(plan) AS m (customer_id bigint, to_pipe_id bigint, distance_m float8)
    INNER JOIN network.customers AS c ON m.customer_id = c.id
    WHERE m.to_pipe_id IS NULL OR m.distance_m > 50;
    IF too_far IS NOT NULL THEN
        PERFORM network.reject(
            'NO_PIPE_NEARBY',
            format('No other eligible Pipe within 50 m of Customer %s', too_far_codes),
            too_far
        );
    END IF;

    UPDATE network.customers AS c SET pipe_id = m.to_pipe_id
    FROM jsonb_to_recordset(plan) AS m (customer_id bigint, to_pipe_id bigint)
    WHERE c.id = m.customer_id;

    moved_ids := ARRAY(
        SELECT m.customer_id FROM jsonb_to_recordset(plan) AS m (customer_id bigint)
    );
    SELECT coalesce(jsonb_agg(
        r.customer || jsonb_build_object(
            'from_pipe', jsonb_build_object('id', p.id, 'asset_code', p.asset_code),
            'distance_m', m.distance_m
        ) ORDER BY r.customer ->> 'nomor_sambungan'
    ), '[]')
    INTO moved
    FROM jsonb_array_elements(network.customer_rows(moved_ids)) AS r (customer)
    INNER JOIN jsonb_to_recordset(plan) AS m (customer_id bigint, distance_m float8)
        ON (r.customer ->> 'id')::bigint = m.customer_id
    INNER JOIN network.pipes AS p ON p.id = move_customers_to_nearest.pipe_id;

    RETURN jsonb_build_object(
        'moved', moved,
        'change_set', network.change_set(
            jsonb_build_object('updated', jsonb_build_object('customers', to_jsonb(moved_ids))),
            'pipes',
            pipe_id
        )
    );
END;
$$;

CREATE OR REPLACE FUNCTION network.load_from_staging(source text, replace boolean)
RETURNS TABLE (layer text, features bigint)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
BEGIN
    -- The graph lock before the table locks, in the order of every other writer.
    PERFORM network.lock_graph();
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

-- migrate:down
DROP TRIGGER customers_lock_graph ON network.customers;
DROP TRIGGER pipes_lock_graph ON network.pipes;
DROP TRIGGER nodes_lock_graph ON network.nodes;
DROP FUNCTION network.lock_graph_before_write();

CREATE OR REPLACE FUNCTION network.lock_pipe(pipe_id bigint, pipe_version integer) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    SELECT p.version INTO current_version FROM network.pipes AS p WHERE p.id = pipe_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Pipe %s no longer exists', pipe_id), ARRAY[pipe_id]
        );
    END IF;
    IF current_version <> pipe_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format('Pipe %s has changed (version %s, not %s)', pipe_id, current_version, pipe_version),
            ARRAY[pipe_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.lock_node(node_id bigint, node_version integer) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    SELECT n.version INTO current_version FROM network.nodes AS n WHERE n.id = node_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Node %s no longer exists', node_id), ARRAY[node_id]
        );
    END IF;
    IF current_version <> node_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format('Node %s has changed (version %s, not %s)', node_id, current_version, node_version),
            ARRAY[node_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.lock_customer(
    customer_id bigint, customer_version integer
) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    current_version integer;
BEGIN
    SELECT c.version INTO current_version
    FROM network.customers AS c WHERE c.id = customer_id
    FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND',
            format('Customer %s no longer exists', customer_id),
            ARRAY[customer_id]
        );
    END IF;
    IF current_version <> customer_version THEN
        PERFORM network.reject(
            'STALE_VERSION',
            format(
                'Customer %s has changed (version %s, not %s)',
                customer_id, current_version, customer_version
            ),
            ARRAY[customer_id]
        );
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION network.move_customers_to_nearest(pipe_id bigint) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    -- [{customer_id, to_pipe_id, distance_m}]: where each Customer goes.
    plan jsonb;
    too_far bigint[];
    too_far_codes text;
    moved_ids bigint[];
    moved jsonb;
BEGIN
    PERFORM set_config('app.operation', 'move-customers', true);
    PERFORM FROM network.pipes AS p WHERE p.id = move_customers_to_nearest.pipe_id FOR UPDATE;
    IF NOT FOUND THEN
        PERFORM network.reject(
            'FEATURE_NOT_FOUND', format('Pipe %s no longer exists', pipe_id), ARRAY[pipe_id]
        );
    END IF;
    PERFORM FROM network.customers AS c
    WHERE c.pipe_id = move_customers_to_nearest.pipe_id
    ORDER BY c.id
    FOR UPDATE;

    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'customer_id', c.id, 'to_pipe_id', nearest.pipe_id, 'distance_m', nearest.distance_m
    )), '[]')
    INTO plan
    FROM network.customers AS c
    LEFT JOIN LATERAL network.nearest_pipe(c.geom, c.pipe_id) AS nearest ON true
    WHERE c.pipe_id = move_customers_to_nearest.pipe_id;

    SELECT
        array_agg(c.id ORDER BY c.nomor_sambungan),
        string_agg(c.nomor_sambungan, ', ' ORDER BY c.nomor_sambungan)
    INTO too_far, too_far_codes
    FROM jsonb_to_recordset(plan) AS m (customer_id bigint, to_pipe_id bigint, distance_m float8)
    INNER JOIN network.customers AS c ON m.customer_id = c.id
    WHERE m.to_pipe_id IS NULL OR m.distance_m > 50;
    IF too_far IS NOT NULL THEN
        PERFORM network.reject(
            'NO_PIPE_NEARBY',
            format('No other eligible Pipe within 50 m of Customer %s', too_far_codes),
            too_far
        );
    END IF;

    UPDATE network.customers AS c SET pipe_id = m.to_pipe_id
    FROM jsonb_to_recordset(plan) AS m (customer_id bigint, to_pipe_id bigint)
    WHERE c.id = m.customer_id;

    moved_ids := ARRAY(
        SELECT m.customer_id FROM jsonb_to_recordset(plan) AS m (customer_id bigint)
    );
    SELECT coalesce(jsonb_agg(
        r.customer || jsonb_build_object(
            'from_pipe', jsonb_build_object('id', p.id, 'asset_code', p.asset_code),
            'distance_m', m.distance_m
        ) ORDER BY r.customer ->> 'nomor_sambungan'
    ), '[]')
    INTO moved
    FROM jsonb_array_elements(network.customer_rows(moved_ids)) AS r (customer)
    INNER JOIN jsonb_to_recordset(plan) AS m (customer_id bigint, distance_m float8)
        ON (r.customer ->> 'id')::bigint = m.customer_id
    INNER JOIN network.pipes AS p ON p.id = move_customers_to_nearest.pipe_id;

    RETURN jsonb_build_object(
        'moved', moved,
        'change_set', network.change_set(
            jsonb_build_object('updated', jsonb_build_object('customers', to_jsonb(moved_ids))),
            'pipes',
            pipe_id
        )
    );
END;
$$;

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

DROP FUNCTION network.lock_graph();
