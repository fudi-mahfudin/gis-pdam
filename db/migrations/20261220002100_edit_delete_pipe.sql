-- migrate:up
-- S8: deleting a Pipe: rule 6 (not with Customers), rule 10 (orphan Junctions go), rule 11.
-- The rejections are triggers, so a direct delete (QGIS, psql) gets the rule code too.

CREATE FUNCTION network.pipes_check_delete() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    customers integer;
BEGIN
    SELECT count(*) INTO customers FROM network.customers AS c WHERE c.pipe_id = OLD.id;
    IF customers > 0 THEN
        PERFORM network.reject(
            'PIPE_HAS_CUSTOMERS',
            format('Pipe %s has %s Customers: move them to another Pipe first', OLD.asset_code, customers),
            ARRAY[OLD.id]
        );
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER pipes_check_delete
BEFORE DELETE ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check_delete();

CREATE FUNCTION network.nodes_check_delete() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    IF network.node_degree(OLD.id) > 0 THEN
        PERFORM network.reject(
            'NODE_HAS_PIPES',
            format('Node %s still has Pipes: delete them first', OLD.asset_code),
            ARRAY[OLD.id]
        );
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER nodes_check_delete
BEFORE DELETE ON network.nodes
FOR EACH ROW EXECUTE FUNCTION network.nodes_check_delete();

-- Rule 10: the Junctions among `node_ids` that have no Pipes are deleted; returns their ids.
CREATE FUNCTION network.remove_orphan_junctions(node_ids bigint[]) RETURNS bigint[]
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    WITH removed AS (
        DELETE FROM network.nodes AS n
        WHERE n.id = ANY(node_ids)
            AND n.node_type = 'Junction'
            AND network.node_degree(n.id) = 0
        RETURNING n.id
    )
    SELECT coalesce(array_agg(removed.id ORDER BY removed.id), '{}') FROM removed;
$$;

-- Deferred to the end of the transaction, so a merge (which deletes a Pipe and hands its far
-- Node to the merged Pipe) is finished before a Junction counts as left with no Pipes.
CREATE FUNCTION network.pipes_remove_orphan_junctions() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM network.remove_orphan_junctions(ARRAY[OLD.start_node_id, OLD.end_node_id]);
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER pipes_remove_orphan_junctions
AFTER DELETE ON network.pipes
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION network.pipes_remove_orphan_junctions();

CREATE FUNCTION network.delete_pipe(pipe_id bigint, pipe_version integer) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    ends bigint[];
    removed bigint[];
BEGIN
    PERFORM set_config('app.operation', 'delete-pipe', true);
    PERFORM network.lock_pipe(pipe_id, pipe_version);
    ends := ARRAY(
        SELECT n.id FROM network.nodes AS n
        INNER JOIN network.pipes AS p ON n.id IN (p.start_node_id, p.end_node_id)
        WHERE p.id = pipe_id
        ORDER BY n.id
        FOR UPDATE OF n
    );
    DELETE FROM network.pipes AS p WHERE p.id = pipe_id;
    removed := network.remove_orphan_junctions(ends);
    RETURN network.change_set(
        jsonb_build_object(
            'updated', jsonb_build_object(
                'nodes', to_jsonb(ARRAY(SELECT e FROM unnest(ends) AS e WHERE e <> ALL(removed)))
            ),
            'deleted', jsonb_build_object(
                'pipes', jsonb_build_array(pipe_id), 'nodes', to_jsonb(removed)
            )
        ),
        'pipes',
        pipe_id
    );
END;
$$;

COMMENT ON FUNCTION network.delete_pipe(bigint, integer) IS
'Delete Pipe `pipe_id`, whose version the client saw as `pipe_version`, in one transaction
labelled delete-pipe. A Junction it leaves with no Pipes is deleted too; other Nodes stay
(validation check 7 reports them) and are listed as updated. Returns the change set
(network.change_set) with feature = the deleted Pipe. Raises FEATURE_NOT_FOUND, STALE_VERSION
and PIPE_HAS_CUSTOMERS (rule 6). A direct DELETE gets the same rule 6 and rule 10 checks from
triggers, and its orphan Junctions are deleted when the transaction commits.';

-- migrate:down
DROP FUNCTION network.delete_pipe(bigint, integer);
DROP TRIGGER pipes_remove_orphan_junctions ON network.pipes;
DROP FUNCTION network.pipes_remove_orphan_junctions();
DROP FUNCTION network.remove_orphan_junctions(bigint[]);
DROP TRIGGER nodes_check_delete ON network.nodes;
DROP FUNCTION network.nodes_check_delete();
DROP TRIGGER pipes_check_delete ON network.pipes;
DROP FUNCTION network.pipes_check_delete();
