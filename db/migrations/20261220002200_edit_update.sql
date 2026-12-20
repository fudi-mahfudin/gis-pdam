-- migrate:up
-- S8: saving a Pipe or a Node (the form's PATCH): attributes and/or geometry, rule 11's version
-- check, a moved Node taking its Pipe ends along, and vertex edits keeping endpoints bound.

-- The attributes a client may write; the rest (id, version, Asset Code, node type, Start/End
-- Node, length) are read-only or derived (ui.md § Selection and attribute form).
CREATE FUNCTION network.check_editable(attrs jsonb, editable text[]) RETURNS void
LANGUAGE plpgsql
IMMUTABLE
SET search_path = pg_catalog
AS $$
DECLARE
    field text;
BEGIN
    SELECT k INTO field FROM jsonb_object_keys(attrs) AS k WHERE k <> ALL(editable) LIMIT 1;
    IF field IS NOT NULL THEN
        PERFORM network.reject('INVALID_VALUE', format('%s is not an editable attribute', field));
    END IF;
END;
$$;

CREATE FUNCTION network.update_pipe(
    pipe_id bigint, pipe_version integer, attrs jsonb, geom public.geometry
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    saved network.pipes;
BEGIN
    PERFORM set_config('app.operation', 'edit', true);
    PERFORM network.check_editable(
        attrs,
        ARRAY[
            'pipe_class', 'distribution_order', 'material', 'nominal_diameter_mm', 'asset_status',
            'installation_year', 'legacy_code', 'notes'
        ]
    );
    PERFORM network.lock_pipe(pipe_id, pipe_version);
    SELECT * INTO saved FROM network.pipes AS p WHERE p.id = pipe_id;
    saved := jsonb_populate_record(saved, attrs);
    -- Rule 2: pipes_check binds each endpoint to its Node (within 1 cm) and rewrites it there.
    UPDATE network.pipes AS p SET
        geom = coalesce(update_pipe.geom, p.geom),
        pipe_class = saved.pipe_class,
        distribution_order = saved.distribution_order,
        material = saved.material,
        nominal_diameter_mm = saved.nominal_diameter_mm,
        asset_status = saved.asset_status,
        installation_year = saved.installation_year,
        legacy_code = saved.legacy_code,
        notes = saved.notes
    WHERE p.id = pipe_id;
    RETURN network.change_set(
        jsonb_build_object('updated', jsonb_build_object('pipes', jsonb_build_array(pipe_id))),
        'pipes',
        pipe_id
    );
END;
$$;

COMMENT ON FUNCTION network.update_pipe(bigint, integer, jsonb, public.geometry) IS
'Save Pipe `pipe_id`, whose version the client saw as `pipe_version`: `attrs` holds the
attributes to change as network.pipes columns (pipe_class, distribution_order, material,
nominal_diameter_mm, asset_status, installation_year, legacy_code, notes; a key set to null
clears it), `geom` the new line (EPSG:32748) or NULL to keep it. Each endpoint must stay within
1 cm of its Node, and is rewritten to it (rule 2). One transaction labelled edit. Returns the
change set (network.change_set) with feature = the Pipe. Raises FEATURE_NOT_FOUND,
STALE_VERSION, INVALID_VALUE (a read-only field, or a coded value outside its domain),
ENDPOINT_WITHOUT_NODE and CUSTOMER_PIPE_CLASS.';

CREATE FUNCTION network.update_node(
    node_id bigint, node_version integer, attrs jsonb, at public.geometry
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    saved network.nodes;
    moved bigint[] := '{}';
BEGIN
    PERFORM set_config('app.operation', CASE WHEN at IS NULL THEN 'edit' ELSE 'move-node' END, true);
    PERFORM network.check_editable(
        attrs,
        ARRAY[
            'asset_status', 'installation_year', 'legacy_code', 'notes', 'valve_kind',
            'normal_position', 'operable', 'diameter_mm', 'serial', 'metered_zone_id',
            'capacity_lps', 'head_m', 'capacity_m3', 'reservoir_type', 'name'
        ]
    );
    PERFORM network.lock_node(node_id, node_version);
    SELECT * INTO saved FROM network.nodes AS n WHERE n.id = node_id;
    saved := jsonb_populate_record(saved, attrs);
    UPDATE network.nodes AS n SET
        geom = coalesce(at, n.geom),
        asset_status = saved.asset_status,
        installation_year = saved.installation_year,
        legacy_code = saved.legacy_code,
        notes = saved.notes,
        valve_kind = saved.valve_kind,
        normal_position = saved.normal_position,
        operable = saved.operable,
        diameter_mm = saved.diameter_mm,
        serial = saved.serial,
        metered_zone_id = saved.metered_zone_id,
        capacity_lps = saved.capacity_lps,
        head_m = saved.head_m,
        capacity_m3 = saved.capacity_m3,
        reservoir_type = saved.reservoir_type,
        name = saved.name
    WHERE n.id = node_id;
    IF at IS NOT NULL THEN
        moved := ARRAY(
            SELECT p.id FROM network.pipes AS p
            WHERE node_id IN (p.start_node_id, p.end_node_id)
            ORDER BY p.id
            FOR UPDATE
        );
        -- The moved Node's Pipe ends follow it (ui.md § Move).
        UPDATE network.pipes AS p SET geom = st_setpoint(p.geom, 0, at) WHERE p.start_node_id = node_id;
        UPDATE network.pipes AS p SET geom = st_setpoint(p.geom, -1, at) WHERE p.end_node_id = node_id;
    END IF;
    RETURN network.change_set(
        jsonb_build_object(
            'updated', jsonb_build_object('nodes', jsonb_build_array(node_id), 'pipes', to_jsonb(moved))
        ),
        'nodes',
        node_id
    );
END;
$$;

COMMENT ON FUNCTION network.update_node(bigint, integer, jsonb, public.geometry) IS
'Save Node `node_id`, whose version the client saw as `node_version`: `attrs` holds the
attributes to change as network.nodes columns (asset_status, installation_year, legacy_code,
notes and the type-specific ones; a key set to null clears it), `at` its new point (EPSG:32748)
or NULL to keep it. A moved Node takes the ends of all its Pipes along. One transaction labelled
edit, or move-node when `at` is given. Returns the change set (network.change_set) with feature
= the Node and its moved Pipes as updated. Raises FEATURE_NOT_FOUND, STALE_VERSION and
INVALID_VALUE (a read-only field such as node_type, an attribute its type lacks, or a coded value
outside its domain).';

-- migrate:down
DROP FUNCTION network.update_node(bigint, integer, jsonb, public.geometry);
DROP FUNCTION network.update_pipe(bigint, integer, jsonb, public.geometry);
DROP FUNCTION network.check_editable(jsonb, text[]);
