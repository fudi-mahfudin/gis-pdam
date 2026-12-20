-- migrate:up
-- S8: deleting a Node: rule 5 (merge, or a Junction in its place), rule 10 and rule 11.

-- Rule 11: lock the target Node and check the version the client saw.
CREATE FUNCTION network.lock_node(node_id bigint, node_version integer) RETURNS void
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

-- Rule 5: the attributes two Pipes must share to merge into one.
CREATE FUNCTION network.pipes_match(a network.pipes, b network.pipes) RETURNS boolean
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT a.pipe_class = b.pipe_class
        AND a.distribution_order IS NOT DISTINCT FROM b.distribution_order
        AND a.material = b.material
        AND a.nominal_diameter_mm = b.nominal_diameter_mm
        AND a.asset_status = b.asset_status;
$$;

-- Rule 5: merge the two Pipes on Node `node_id` into the longer one, which keeps its id, Asset
-- Code, direction and other attributes; the shorter one's Customers move onto it. The Node is
-- left with no Pipes. Returns the moved Customers.
CREATE FUNCTION network.merge_pipes(
    node_id bigint,
    kept network.pipes,
    other network.pipes,
    OUT moved_customer_ids bigint[]
)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    -- The other Pipe as a line leaving the Node, and the Node at its far end.
    away geometry := CASE WHEN other.start_node_id = node_id THEN other.geom ELSE st_reverse(other.geom) END;
    far_node bigint := CASE WHEN other.start_node_id = node_id THEN other.end_node_id ELSE other.start_node_id END;
BEGIN
    WITH moved AS (
        UPDATE network.customers AS c SET pipe_id = kept.id
        WHERE c.pipe_id = other.id
        RETURNING c.id
    )
    SELECT coalesce(array_agg(moved.id ORDER BY moved.id), '{}') INTO moved_customer_ids FROM moved;
    DELETE FROM network.pipes AS p WHERE p.id = other.id;
    IF kept.end_node_id = node_id THEN
        UPDATE network.pipes AS p
        SET geom = st_removerepeatedpoints(st_makeline(kept.geom, away)), end_node_id = far_node
        WHERE p.id = kept.id;
    ELSE
        UPDATE network.pipes AS p
        SET
            geom = st_removerepeatedpoints(st_makeline(st_reverse(away), kept.geom)),
            start_node_id = far_node
        WHERE p.id = kept.id;
    END IF;
END;
$$;

-- Rule 5: a Junction in place of Node `node_id`, taking its Pipes and its Asset Status.
CREATE FUNCTION network.replace_with_junction(node_id bigint) RETURNS bigint
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    junction bigint;
BEGIN
    junction := network.new_node(
        jsonb_build_object(
            'node_type', 'Junction',
            'asset_status', (SELECT n.asset_status FROM network.nodes AS n WHERE n.id = node_id)
        ),
        (SELECT n.geom FROM network.nodes AS n WHERE n.id = node_id)
    );
    UPDATE network.pipes AS p SET start_node_id = junction WHERE p.start_node_id = node_id;
    UPDATE network.pipes AS p SET end_node_id = junction WHERE p.end_node_id = node_id;
    RETURN junction;
END;
$$;

CREATE FUNCTION network.delete_node(node_id bigint, node_version integer) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    node network.nodes;
    pipes network.pipes[];
    kept network.pipes;
    other network.pipes;
    moved bigint[];
    junction bigint;
BEGIN
    PERFORM set_config('app.operation', 'delete-node', true);
    PERFORM network.lock_node(node_id, node_version);
    SELECT * INTO node FROM network.nodes AS n WHERE n.id = node_id;
    pipes := ARRAY(
        SELECT p FROM network.pipes AS p
        WHERE node_id IN (p.start_node_id, p.end_node_id)
        ORDER BY p.length_m DESC, p.id
        FOR UPDATE
    );

    IF cardinality(pipes) = 0 THEN
        DELETE FROM network.nodes AS n WHERE n.id = node_id;
        RETURN network.change_set(
            jsonb_build_object('deleted', jsonb_build_object('nodes', jsonb_build_array(node_id))),
            'nodes',
            node_id
        );
    END IF;
    -- Rule 10: a dead end or a tee (a Pipe from the Node back to itself counts twice).
    IF cardinality(pipes) <> 2 OR network.node_degree(node_id) <> 2 THEN
        PERFORM network.reject(
            'NODE_HAS_PIPES',
            format(
                'Node %s is at a dead end or a tee (%s Pipes): delete its Pipes first',
                node.asset_code, network.node_degree(node_id)
            ),
            ARRAY[node_id]
        );
    END IF;

    kept := pipes[1];
    other := pipes[2];
    IF network.pipes_match(kept, other) THEN
        moved := network.merge_pipes(node_id, kept, other);
        DELETE FROM network.nodes AS n WHERE n.id = node_id;
        RETURN network.change_set(
            jsonb_build_object(
                'updated', jsonb_build_object(
                    'pipes', jsonb_build_array(kept.id),
                    'customers', to_jsonb(moved)
                ),
                'deleted', jsonb_build_object(
                    'pipes', jsonb_build_array(other.id), 'nodes', jsonb_build_array(node_id)
                )
            ),
            'pipes',
            kept.id
        );
    END IF;
    IF node.node_type = 'Junction' THEN
        PERFORM network.reject(
            'MERGE_MISMATCH',
            format(
                'the Pipes on Junction %s differ (Pipe Class, Distribution Order, Material, '
                'Nominal Diameter or Asset Status), so they cannot merge',
                node.asset_code
            ),
            ARRAY[node_id, kept.id, other.id]
        );
    END IF;

    junction := network.replace_with_junction(node_id);
    DELETE FROM network.nodes AS n WHERE n.id = node_id;
    RETURN network.change_set(
        jsonb_build_object(
            'created', jsonb_build_object('nodes', jsonb_build_array(junction)),
            'updated', jsonb_build_object('pipes', jsonb_build_array(kept.id, other.id)),
            'deleted', jsonb_build_object('nodes', jsonb_build_array(node_id))
        ),
        'nodes',
        junction
    );
END;
$$;

COMMENT ON FUNCTION network.delete_node(bigint, integer) IS
'Delete Node `node_id`, whose version the client saw as `node_version`, in one transaction
labelled delete-node. A Node with no Pipes is deleted. A degree-2 Node whose two Pipes match
(Pipe Class, Distribution Order, Material, Nominal Diameter, Asset Status) is deleted and its
Pipes merge into the longer one, which keeps its id, Asset Code and other attributes and takes
the other''s Customers (rule 5); feature = the merged Pipe. With mismatched Pipes any node type
but a Junction is replaced by a new Junction (its Asset Status) joining the two Pipes; feature =
that Junction. Returns the change set (network.change_set). Raises FEATURE_NOT_FOUND,
STALE_VERSION, NODE_HAS_PIPES (a dead end, or degree 3 or more: rule 10) and MERGE_MISMATCH
(a degree-2 Junction with mismatched Pipes).';

-- migrate:down
DROP FUNCTION network.delete_node(bigint, integer);
DROP FUNCTION network.replace_with_junction(bigint);
DROP FUNCTION network.merge_pipes(bigint, network.pipes, network.pipes);
DROP FUNCTION network.pipes_match(network.pipes, network.pipes);
DROP FUNCTION network.lock_node(bigint, integer);
