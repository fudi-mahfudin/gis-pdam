-- migrate:up
-- S7: drawing a Pipe: Node ends, tees (rule 4) and auto-Junctions at free ends (rule 2).

-- One end of a drawn Pipe, as a Node id: the Node it ends on, a new tee Junction where it ends
-- on a Pipe (split there), or at a free end the Node within 1 cm, else a new Junction (rule 2).
-- `ids` accumulates the change set; `split_from`/`split_piece` let the other end of the same
-- drawing find the piece it now lies on.
CREATE FUNCTION network.pipe_end(
    end_at jsonb,
    at public.geometry,
    asset_status text,
    split_from bigint,
    split_piece bigint,
    INOUT ids jsonb,
    OUT node_id bigint,
    OUT new_piece bigint
)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    target bigint := (end_at ->> 'pipe_id')::bigint;
    junction jsonb := jsonb_build_object('node_type', 'Junction', 'asset_status', asset_status);
    split record;
BEGIN
    IF end_at ? 'node_id' THEN
        node_id := (end_at ->> 'node_id')::bigint;
        IF NOT EXISTS (SELECT FROM network.nodes AS n WHERE n.id = node_id) THEN
            PERFORM network.reject(
                'FEATURE_NOT_FOUND', format('Node %s no longer exists', node_id), ARRAY[node_id]
            );
        END IF;
        ids := jsonb_insert(ids, '{updated,nodes,-1}', to_jsonb(node_id), true);
    ELSIF target IS NOT NULL THEN
        IF target = split_from THEN
            SELECT p.id INTO target FROM network.pipes AS p
            WHERE p.id IN (split_from, split_piece)
            ORDER BY p.geom <-> at
            LIMIT 1;
        END IF;
        node_id := network.new_node(junction, network.point_on_pipe(target, at));
        split := network.split_pipe(target, node_id);
        new_piece := split.new_pipe_id;
        ids := jsonb_insert(ids, '{created,nodes,-1}', to_jsonb(node_id), true);
        ids := jsonb_insert(ids, '{created,pipes,-1}', to_jsonb(new_piece), true);
        IF target <> split_piece OR split_piece IS NULL THEN
            ids := jsonb_insert(ids, '{updated,pipes,-1}', to_jsonb(target), true);
        END IF;
        ids := jsonb_set(
            ids, '{updated,customers}',
            (ids -> 'updated' -> 'customers') || to_jsonb(split.moved_customer_ids)
        );
    ELSE
        SELECT n.id INTO node_id FROM network.nodes AS n
        WHERE st_dwithin(n.geom, at, 0.01)
        ORDER BY n.geom <-> at
        LIMIT 1;
        IF node_id IS NULL THEN
            node_id := network.new_node(junction, at);
            ids := jsonb_insert(ids, '{created,nodes,-1}', to_jsonb(node_id), true);
        ELSE
            ids := jsonb_insert(ids, '{updated,nodes,-1}', to_jsonb(node_id), true);
        END IF;
    END IF;
END;
$$;

CREATE FUNCTION network.create_pipe(
    pipe jsonb, geom public.geometry, start_at jsonb, end_at jsonb
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    attrs network.pipes := jsonb_populate_record(NULL::network.pipes, pipe);
    ids jsonb := '{"created": {"pipes": [], "nodes": []},
        "updated": {"pipes": [], "nodes": [], "customers": []}}';
    first record;
    last record;
    new_pipe bigint;
BEGIN
    PERFORM set_config('app.operation', 'create-pipe', true);
    -- Rule 11: lock and check every Pipe the drawing ends on before anything changes.
    IF start_at ? 'pipe_id' THEN
        PERFORM network.lock_pipe((start_at ->> 'pipe_id')::bigint, (start_at ->> 'version')::integer);
    END IF;
    IF end_at ? 'pipe_id' THEN
        PERFORM network.lock_pipe((end_at ->> 'pipe_id')::bigint, (end_at ->> 'version')::integer);
    END IF;

    first := network.pipe_end(start_at, st_startpoint(geom), attrs.asset_status, NULL, NULL, ids);
    ids := first.ids;
    last := network.pipe_end(
        end_at, st_endpoint(geom), attrs.asset_status,
        (start_at ->> 'pipe_id')::bigint, first.new_piece, ids
    );
    ids := last.ids;
    -- The DB rewrites endpoints to the exact Node coordinate (rule 2); a Node end more than 1 cm
    -- away is still rejected by pipes_check.
    IF NOT start_at ? 'node_id' THEN
        geom := st_setpoint(geom, 0, (SELECT n.geom FROM network.nodes AS n WHERE n.id = first.node_id));
    END IF;
    IF NOT end_at ? 'node_id' THEN
        geom := st_setpoint(geom, -1, (SELECT n.geom FROM network.nodes AS n WHERE n.id = last.node_id));
    END IF;

    INSERT INTO network.pipes (
        geom, start_node_id, end_node_id, pipe_class, distribution_order, material,
        nominal_diameter_mm, asset_status, installation_year, legacy_code, notes
    ) VALUES (
        geom, first.node_id, last.node_id, attrs.pipe_class, attrs.distribution_order,
        attrs.material, attrs.nominal_diameter_mm, attrs.asset_status, attrs.installation_year,
        attrs.legacy_code, attrs.notes
    ) RETURNING id INTO new_pipe;
    ids := jsonb_insert(ids, '{created,pipes,-1}', to_jsonb(new_pipe), true);
    RETURN network.change_set(ids, 'pipes', new_pipe);
END;
$$;

COMMENT ON FUNCTION network.create_pipe(jsonb, public.geometry, jsonb, jsonb) IS
'Draw a Pipe: `pipe` holds its attributes as network.pipes columns (pipe_class,
distribution_order, material, nominal_diameter_mm, asset_status, ...), `geom` its line
(EPSG:32748). Each end (`start_at`, `end_at`) is {"node_id": n} (ends on that Node), {"pipe_id":
p, "version": v} (ends on that Pipe: rule 4 splits it at a new tee Junction) or {} (a free end:
the Node within 1 cm, else a new Junction). New Junctions take the Pipe''s Asset Status. One
transaction labelled create-pipe. Returns the change set (network.change_set) with feature = the
new Pipe; updated.nodes lists existing end Nodes, whose Pipes changed. Raises FEATURE_NOT_FOUND,
STALE_VERSION, POINT_NOT_ON_PIPE, ENDPOINT_WITHOUT_NODE, NODE_DEGREE and INVALID_VALUE.';

-- migrate:down
DROP FUNCTION network.create_pipe(jsonb, public.geometry, jsonb, jsonb);
DROP FUNCTION network.pipe_end(jsonb, public.geometry, text, bigint, bigint, jsonb);
