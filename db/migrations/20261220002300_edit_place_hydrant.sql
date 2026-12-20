-- migrate:up
-- S8: Place Hydrant (ui.md § Place Node on Pipe): a Hydrant replaces a dead-end Junction, with
-- no split (rule 3: a Hydrant has exactly one Pipe).

CREATE FUNCTION network.place_hydrant(junction_id bigint, junction_version integer, node jsonb)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    junction network.nodes;
    pipe_id bigint;
    hydrant bigint;
BEGIN
    PERFORM set_config('app.operation', 'place-hydrant', true);
    PERFORM network.lock_node(junction_id, junction_version);
    SELECT * INTO junction FROM network.nodes AS n WHERE n.id = junction_id;
    IF junction.node_type <> 'Junction' OR network.node_degree(junction_id) <> 1 THEN
        PERFORM network.reject(
            'HYDRANT_NOT_ON_DEAD_END',
            format(
                'a Hydrant replaces a Junction at a dead end; %s is a %s with %s Pipes',
                junction.asset_code, junction.node_type, network.node_degree(junction_id)
            ),
            ARRAY[junction_id]
        );
    END IF;
    SELECT p.id INTO pipe_id FROM network.pipes AS p
    WHERE junction_id IN (p.start_node_id, p.end_node_id)
    FOR UPDATE;

    hydrant := network.new_node(node || '{"node_type": "Hydrant"}', junction.geom);
    UPDATE network.pipes AS p SET start_node_id = hydrant WHERE p.start_node_id = junction_id;
    UPDATE network.pipes AS p SET end_node_id = hydrant WHERE p.end_node_id = junction_id;
    DELETE FROM network.nodes AS n WHERE n.id = junction_id;
    RETURN network.change_set(
        jsonb_build_object(
            'created', jsonb_build_object('nodes', jsonb_build_array(hydrant)),
            'updated', jsonb_build_object('pipes', jsonb_build_array(pipe_id)),
            'deleted', jsonb_build_object('nodes', jsonb_build_array(junction_id))
        ),
        'nodes',
        hydrant
    );
END;
$$;

COMMENT ON FUNCTION network.place_hydrant(bigint, integer, jsonb) IS
'Replace the dead-end Junction `junction_id` (version `junction_version` as the client saw it)
with a new Hydrant at the same point on the same Pipe, in one transaction labelled
place-hydrant. `node` holds the Hydrant''s attributes as network.nodes columns (asset_status,
diameter_mm, installation_year, ...). Returns the change set (network.change_set) with feature =
the Hydrant. Raises FEATURE_NOT_FOUND, STALE_VERSION, HYDRANT_NOT_ON_DEAD_END (not a Junction
with exactly one Pipe) and INVALID_VALUE.';

-- migrate:down
DROP FUNCTION network.place_hydrant(bigint, integer, jsonb);
