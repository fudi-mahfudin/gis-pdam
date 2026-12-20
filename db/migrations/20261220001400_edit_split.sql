-- migrate:up
-- S7: rule 4 (split) as insert-node, change sets and the snapping index's GeoJSON.

-- A rejection that names the features it is about: HINT carries {"feature_ids": [...]}.
CREATE FUNCTION network.reject(rule text, message text, feature_ids bigint[]) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    RAISE EXCEPTION USING
        MESSAGE = message,
        DETAIL = rule,
        HINT = jsonb_build_object('feature_ids', to_jsonb(feature_ids))::text;
END;
$$;

COMMENT ON FUNCTION network.reject(text, text, bigint[]) IS
'As network.reject(rule, message), and HINT = {"feature_ids": [...]}: the features the rejection
is about, for api/ to return. Never returns.';

-- The number of Pipes on a Node (a Pipe that starts and ends on it counts twice).
CREATE FUNCTION network.node_degree(node_id bigint) RETURNS integer
LANGUAGE sql
STABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT (
        (SELECT count(*) FROM network.pipes AS p WHERE p.start_node_id = node_degree.node_id)
        + (SELECT count(*) FROM network.pipes AS p WHERE p.end_node_id = node_degree.node_id)
    )::integer;
$$;

COMMENT ON FUNCTION network.node_degree(bigint) IS
'Rule 3: the number of Pipes on Node `node_id`. Raises no rule codes.';

-- One feature as the editor's GeoJSON (EPSG:4326): what the snapping index and the map need.
CREATE FUNCTION network.edit_feature(layer text, feature_id bigint) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    CASE layer
        WHEN 'pipes' THEN
            RETURN (
                SELECT jsonb_build_object(
                    'type', 'Feature',
                    'id', p.id,
                    'geometry', st_asgeojson(st_transform(p.geom, 4326))::jsonb,
                    'properties', jsonb_build_object(
                        'id', p.id, 'version', p.version, 'asset_code', p.asset_code,
                        'pipe_class', p.pipe_class, 'start_node_id', p.start_node_id,
                        'end_node_id', p.end_node_id
                    )
                )
                FROM network.pipes AS p WHERE p.id = feature_id
            );
        WHEN 'nodes' THEN
            RETURN (
                SELECT jsonb_build_object(
                    'type', 'Feature',
                    'id', n.id,
                    'geometry', st_asgeojson(st_transform(n.geom, 4326))::jsonb,
                    'properties', jsonb_build_object(
                        'id', n.id, 'version', n.version, 'asset_code', n.asset_code,
                        'node_type', n.node_type,
                        -- Rule 3: a Node with its maximum of Pipes takes no more (ui.md § Draw Pipe).
                        'full', coalesce(
                            network.node_degree(n.id) >= network.node_max_degree(n.node_type),
                            false
                        )
                    )
                )
                FROM network.nodes AS n WHERE n.id = feature_id
            );
        WHEN 'customers' THEN
            RETURN (
                SELECT jsonb_build_object(
                    'type', 'Feature',
                    'id', c.id,
                    'geometry', st_asgeojson(st_transform(c.geom, 4326))::jsonb,
                    'properties', jsonb_build_object(
                        'id', c.id, 'version', c.version, 'pipe_id', c.pipe_id
                    )
                )
                FROM network.customers AS c WHERE c.id = feature_id
            );
        ELSE
            RAISE EXCEPTION 'unknown layer %', layer;
    END CASE;
END;
$$;

COMMENT ON FUNCTION network.edit_feature(text, bigint) IS
'One Pipe, Node or Customer (layer pipes, nodes, customers) as a GeoJSON Feature in EPSG:4326 for
the editor: id, and properties id, version and, per layer, asset_code, pipe_class, start_node_id,
end_node_id (pipes); asset_code, node_type, full (nodes: true when the Node has the most Pipes
its type takes, rule 3); pipe_id (customers). NULL if absent. Raises no rule codes.';

CREATE FUNCTION network.edit_features(
    layer text, west double precision, south double precision, east double precision,
    north double precision
) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    box geometry := st_transform(st_makeenvelope(west, south, east, north, 4326), 32748);
    found bigint[];
BEGIN
    CASE layer
        WHEN 'pipes' THEN
            found := ARRAY(SELECT p.id FROM network.pipes AS p WHERE p.geom && box);
        WHEN 'nodes' THEN
            found := ARRAY(SELECT n.id FROM network.nodes AS n WHERE n.geom && box);
        ELSE
            RAISE EXCEPTION 'unknown layer %', layer;
    END CASE;
    RETURN jsonb_build_object(
        'type', 'FeatureCollection',
        'features', coalesce(
            (SELECT jsonb_agg(network.edit_feature(layer, f.id)) FROM unnest(found) AS f (id)),
            '[]'::jsonb
        )
    );
END;
$$;

COMMENT ON FUNCTION network.edit_features(
    text, double precision, double precision, double precision, double precision
) IS
'The Pipes or Nodes (layer pipes, nodes) whose bounding box meets the lon/lat bbox, as a GeoJSON
FeatureCollection of network.edit_feature(): the snapping index of Edit Mode (ADR 0004). Raises no
rule codes.';

CREATE FUNCTION network.change_set_features(ids jsonb) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_object_agg(
        l.layer,
        coalesce(
            (
                SELECT jsonb_agg(network.edit_feature(l.layer, i.id::bigint) ORDER BY i.id::bigint)
                FROM (SELECT DISTINCT e.id FROM jsonb_array_elements_text(ids -> l.layer) AS e (id)) AS i
            ),
            '[]'::jsonb
        )
    )
    FROM unnest(ARRAY['pipes', 'nodes', 'customers']) AS l (layer);
$$;

-- The change set of a write: {created, updated, deleted} per layer (pipes, nodes, customers);
-- created and updated hold network.edit_feature() Features, deleted holds ids. `feature` is the
-- {layer, id} the write was about (the editor selects it).
CREATE FUNCTION network.change_set(ids jsonb, subject_layer text, subject_id bigint) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object(
        'created', network.change_set_features(ids -> 'created'),
        'updated', network.change_set_features(ids -> 'updated'),
        'deleted', jsonb_build_object(
            'pipes', coalesce(ids -> 'deleted' -> 'pipes', '[]'),
            'nodes', coalesce(ids -> 'deleted' -> 'nodes', '[]'),
            'customers', coalesce(ids -> 'deleted' -> 'customers', '[]')
        ),
        'feature', jsonb_build_object('layer', subject_layer, 'id', subject_id)
    );
$$;

COMMENT ON FUNCTION network.change_set(jsonb, text, bigint) IS
'Builds a change set from {created|updated|deleted: {pipes|nodes|customers: [ids]}}: created and
updated as network.edit_feature() Features with their new version, deleted as ids, and feature =
{layer, id} of the write''s subject. Raises no rule codes.';

-- Rule 11: lock the target Pipe and check the version the client saw.
CREATE FUNCTION network.lock_pipe(pipe_id bigint, pipe_version integer) RETURNS void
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

-- Rule 4: split locked Pipe `pipe_id` at Node `node_id` (which lies on it). The longer piece keeps
-- the id and Asset Code, the shorter one is a new Pipe with the same attributes, and each
-- Customer goes to the nearer piece.
CREATE FUNCTION network.split_pipe(
    pipe_id bigint, node_id bigint, OUT new_pipe_id bigint, OUT moved_customer_ids bigint[]
)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    pipe network.pipes;
    at geometry;
    fraction double precision;
    head geometry;
    tail geometry;
BEGIN
    SELECT * INTO pipe FROM network.pipes AS p WHERE p.id = pipe_id;
    SELECT n.geom INTO at FROM network.nodes AS n WHERE n.id = node_id;
    fraction := st_linelocatepoint(pipe.geom, at);
    head := st_setpoint(st_linesubstring(pipe.geom, 0, fraction), -1, at);
    tail := st_setpoint(st_linesubstring(pipe.geom, fraction, 1), 0, at);

    IF st_length(head) >= st_length(tail) THEN
        UPDATE network.pipes AS p SET geom = head, end_node_id = node_id WHERE p.id = pipe_id;
        INSERT INTO network.pipes (
            geom, start_node_id, end_node_id, pipe_class, distribution_order, material,
            nominal_diameter_mm, asset_status, installation_year, legacy_code, notes
        ) VALUES (
            tail, node_id, pipe.end_node_id, pipe.pipe_class, pipe.distribution_order,
            pipe.material, pipe.nominal_diameter_mm, pipe.asset_status, pipe.installation_year,
            pipe.legacy_code, pipe.notes
        ) RETURNING id INTO new_pipe_id;
    ELSE
        UPDATE network.pipes AS p SET geom = tail, start_node_id = node_id WHERE p.id = pipe_id;
        INSERT INTO network.pipes (
            geom, start_node_id, end_node_id, pipe_class, distribution_order, material,
            nominal_diameter_mm, asset_status, installation_year, legacy_code, notes
        ) VALUES (
            head, pipe.start_node_id, node_id, pipe.pipe_class, pipe.distribution_order,
            pipe.material, pipe.nominal_diameter_mm, pipe.asset_status, pipe.installation_year,
            pipe.legacy_code, pipe.notes
        ) RETURNING id INTO new_pipe_id;
    END IF;

    WITH moved AS (
        UPDATE network.customers AS c SET pipe_id = new_pipe_id
        FROM network.pipes AS kept, network.pipes AS piece
        WHERE c.pipe_id = split_pipe.pipe_id
            AND kept.id = split_pipe.pipe_id
            AND piece.id = new_pipe_id
            AND st_distance(c.geom, piece.geom) < st_distance(c.geom, kept.geom)
        RETURNING c.id
    )
    SELECT coalesce(array_agg(moved.id), '{}') INTO moved_customer_ids FROM moved;
END;
$$;

-- The point on Pipe `pipe_id` nearest to `at`, which must be within 1 m of the Pipe and at least
-- 1 cm from both its Nodes (rule 4 needs two pieces).
CREATE FUNCTION network.point_on_pipe(pipe_id bigint, at public.geometry) RETURNS public.geometry
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
DECLARE
    pipe geometry;
    fraction double precision;
BEGIN
    SELECT p.geom INTO pipe FROM network.pipes AS p WHERE p.id = pipe_id;
    fraction := st_linelocatepoint(pipe, at);
    IF st_distance(pipe, at) > 1
        OR fraction * st_length(pipe) < 0.01
        OR (1 - fraction) * st_length(pipe) < 0.01 THEN
        PERFORM network.reject(
            'POINT_NOT_ON_PIPE',
            format('the point %s is not on Pipe %s, away from its Nodes', st_astext(at), pipe_id),
            ARRAY[pipe_id]
        );
    END IF;
    RETURN st_lineinterpolatepoint(pipe, fraction);
END;
$$;

CREATE FUNCTION network.new_node(node jsonb, at public.geometry) RETURNS bigint
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    INSERT INTO network.nodes (
        node_type, geom, asset_status, installation_year, legacy_code, notes, valve_kind,
        normal_position, operable, diameter_mm, serial, metered_zone_id, capacity_lps, head_m,
        capacity_m3, reservoir_type, name
    )
    SELECT
        r.node_type, at, r.asset_status, r.installation_year, r.legacy_code, r.notes,
        r.valve_kind, r.normal_position, r.operable, r.diameter_mm, r.serial,
        r.metered_zone_id, r.capacity_lps, r.head_m, r.capacity_m3, r.reservoir_type, r.name
    FROM jsonb_populate_record(NULL::network.nodes, node) AS r
    RETURNING id;
$$;

CREATE FUNCTION network.insert_node(
    pipe_id bigint, pipe_version integer, at public.geometry, node jsonb
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    node_id bigint;
    split record;
BEGIN
    PERFORM set_config('app.operation', 'insert-node', true);
    PERFORM network.lock_pipe(pipe_id, pipe_version);
    node_id := network.new_node(node, network.point_on_pipe(pipe_id, at));
    split := network.split_pipe(pipe_id, node_id);
    RETURN network.change_set(
        jsonb_build_object(
            'created', jsonb_build_object(
                'nodes', jsonb_build_array(node_id), 'pipes', jsonb_build_array(split.new_pipe_id)
            ),
            'updated', jsonb_build_object(
                'pipes', jsonb_build_array(pipe_id),
                'customers', to_jsonb(split.moved_customer_ids)
            )
        ),
        'nodes',
        node_id
    );
END;
$$;

COMMENT ON FUNCTION network.insert_node(bigint, integer, public.geometry, jsonb) IS
'Rule 4: place a new Node on Pipe `pipe_id` at the point of the Pipe nearest `at` (EPSG:32748)
and split the Pipe there, in one transaction labelled insert-node. `node` holds the Node''s
attributes as network.nodes columns (node_type, asset_status, valve_kind, ...). The longer piece
keeps the id and Asset Code; the shorter is a new Pipe with the same attributes; each Customer
goes to the nearer piece. Returns the change set (network.change_set) with feature = the new
Node. Raises FEATURE_NOT_FOUND (no such Pipe), STALE_VERSION (`pipe_version` is not current),
POINT_NOT_ON_PIPE (more than 1 m from the Pipe, or within 1 cm of one of its Nodes), and the
Node rules (INVALID_VALUE, NODE_DEGREE).';

-- migrate:down
DROP FUNCTION network.insert_node(bigint, integer, public.geometry, jsonb);
DROP FUNCTION network.new_node(jsonb, public.geometry);
DROP FUNCTION network.point_on_pipe(bigint, public.geometry);
DROP FUNCTION network.split_pipe(bigint, bigint);
DROP FUNCTION network.lock_pipe(bigint, integer);
DROP FUNCTION network.change_set(jsonb, text, bigint);
DROP FUNCTION network.change_set_features(jsonb);
DROP FUNCTION network.edit_features(
    text, double precision, double precision, double precision, double precision
);
DROP FUNCTION network.edit_feature(text, bigint);
DROP FUNCTION network.node_degree(bigint);
DROP FUNCTION network.reject(text, text, bigint[]);
