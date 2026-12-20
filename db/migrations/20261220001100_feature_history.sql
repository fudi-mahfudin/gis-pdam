-- migrate:up
-- S6: one feature with its derived values, and its Edit History (ui.md § Selection).

-- A Zone, Pipe or Node as the {id, code} the form shows for a reference.
CREATE FUNCTION network.zone_ref(zone_id bigint) RETURNS jsonb
LANGUAGE sql
STABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object('id', zn.id, 'code', zn.code, 'name', zn.name)
    FROM network.zones AS zn
    WHERE zn.id = zone_ref.zone_id;
$$;

COMMENT ON FUNCTION network.zone_ref(bigint) IS
'Zone `zone_id` as {id, code, name}; NULL if there is no such Zone. Raises no rule codes.';

CREATE FUNCTION network.node_ref(node_id bigint) RETURNS jsonb
LANGUAGE sql
STABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object('id', n.id, 'asset_code', n.asset_code, 'node_type', n.node_type)
    FROM network.nodes AS n
    WHERE n.id = node_ref.node_id;
$$;

COMMENT ON FUNCTION network.node_ref(bigint) IS
'Node `node_id` as {id, asset_code, node_type}; NULL if there is no such Node. Raises no rule
codes.';

CREATE FUNCTION network.pipe_ref(pipe_id bigint) RETURNS jsonb
LANGUAGE sql
STABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object('id', p.id, 'asset_code', p.asset_code, 'pipe_class', p.pipe_class)
    FROM network.pipes AS p
    WHERE p.id = pipe_ref.pipe_id;
$$;

COMMENT ON FUNCTION network.pipe_ref(bigint) IS
'Pipe `pipe_id` as {id, asset_code, pipe_class}; NULL if there is no such Pipe. Raises no rule
codes.';

CREATE FUNCTION network.feature(layer text, feature_id bigint) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    CASE layer
        WHEN 'pipes' THEN
            RETURN (
                SELECT
                    to_jsonb(p) - 'geom' - 'start_node_id' - 'end_node_id'
                    || jsonb_build_object(
                        'start_node', network.node_ref(p.start_node_id),
                        'end_node', network.node_ref(p.end_node_id),
                        'customer_count',
                        (SELECT count(*) FROM network.customers AS c WHERE c.pipe_id = p.id),
                        'zone', network.zone_ref(network.pipe_zone_id(p.geom)),
                        'geometry', st_asgeojson(st_transform(p.geom, 4326))::jsonb
                    )
                FROM network.pipes AS p
                WHERE p.id = feature_id
            );
        WHEN 'nodes' THEN
            RETURN (
                SELECT
                    to_jsonb(n) - 'geom' - 'metered_zone_id'
                    || jsonb_build_object(
                        'metered_zone', network.zone_ref(n.metered_zone_id),
                        'connected_pipes', coalesce(
                            (
                                SELECT jsonb_agg(network.pipe_ref(p.id) ORDER BY p.asset_code)
                                FROM network.pipes AS p
                                WHERE p.start_node_id = n.id OR p.end_node_id = n.id
                            ),
                            '[]'::jsonb
                        ),
                        'zone', network.zone_ref(network.point_zone_id(n.geom)),
                        'geometry', st_asgeojson(st_transform(n.geom, 4326))::jsonb
                    )
                FROM network.nodes AS n
                WHERE n.id = feature_id
            );
        WHEN 'customers' THEN
            RETURN (
                SELECT
                    to_jsonb(c) - 'geom' - 'pipe_id' - 'golongan_tarif_id'
                    || jsonb_build_object(
                        'golongan_tarif', (
                            SELECT
                                jsonb_build_object(
                                    'id', g.id, 'code', g.code, 'name', g.name,
                                    'kelompok', g.kelompok
                                )
                            FROM network.golongan_tarif AS g
                            WHERE g.id = c.golongan_tarif_id
                        ),
                        'pipe', network.pipe_ref(c.pipe_id),
                        'zone', network.zone_ref(network.point_zone_id(c.geom)),
                        'geometry', st_asgeojson(st_transform(c.geom, 4326))::jsonb
                    )
                FROM network.customers AS c
                WHERE c.id = feature_id
            );
        WHEN 'zones' THEN
            RETURN (
                SELECT
                    to_jsonb(zn) - 'geom'
                    || jsonb_build_object(
                        'geometry', st_asgeojson(st_transform(zn.geom, 4326))::jsonb
                    )
                FROM network.zones AS zn
                WHERE zn.id = feature_id
            );
        ELSE
            RAISE EXCEPTION USING
                ERRCODE = 'invalid_parameter_value',
                MESSAGE = format('no layer %L: pipes, nodes, customers or zones', layer);
    END CASE;
END;
$$;

COMMENT ON FUNCTION network.feature(text, bigint) IS
'One feature of `layer` (pipes, nodes, customers or zones) with its derived values, as jsonb;
NULL if there is no feature `feature_id`. Every stored attribute except geom and the raw
reference ids, plus `geometry` (GeoJSON, EPSG:4326) and, per layer:
pipes: length_m, start_node and end_node ({id, asset_code, node_type}), customer_count, zone;
nodes: connected_pipes ([{id, asset_code, pipe_class}]), metered_zone, zone;
customers: golongan_tarif ({id, code, name, kelompok}), pipe ({id, asset_code, pipe_class}),
zone (name and address included). zone is the derived Zone as {id, code, name}, NULL outside
every Zone. Raises no rule codes; an unknown layer is invalid_parameter_value.';

CREATE FUNCTION network.feature_history(layer text, feature_id bigint)
RETURNS TABLE (
    at timestamptz,
    actor text,
    operation text,
    change text,
    changes jsonb,
    geometry_changed boolean,
    file text
)
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    WITH logged AS (
        SELECT
            al.id AS seq,
            al.at,
            al.actor,
            tx.operation,
            CASE al.op WHEN 'I' THEN 'created' WHEN 'U' THEN 'updated' ELSE 'deleted' END
                AS change,
            coalesce(
                (
                    SELECT
                        jsonb_agg(
                            jsonb_build_object(
                                'field', attr.key,
                                'old', al.old ->> attr.key,
                                'new', al.new ->> attr.key
                            )
                            ORDER BY attr.key
                        )
                    FROM jsonb_each(al.new) AS attr
                    -- Geometry changes show only as "geometry changed" (ui.md § Selection);
                    -- version and length_m follow from other changes.
                    WHERE
                        al.op = 'U'
                        AND attr.key NOT IN ('id', 'version', 'geom', 'length_m')
                        AND attr.value IS DISTINCT FROM al.old -> attr.key
                ),
                '[]'::jsonb
            ) AS changes,
            (al.op = 'U' AND al.new -> 'geom' IS DISTINCT FROM al.old -> 'geom')
                AS geometry_changed,
            NULL::text AS file
        FROM network.audit_log AS al
        INNER JOIN network.audit_tx AS tx ON al.txid = tx.txid
        WHERE al.table_name = feature_history.layer AND al.feature_id = feature_history.feature_id
    ),

    -- The Load writes no per-row audit (schema.md § Audit): a feature with no "created" entry
    -- came in with the latest Load.
    loaded AS (
        SELECT
            0::bigint AS seq,
            tx.at,
            tx.actor,
            tx.operation,
            'loaded' AS change,
            '[]'::jsonb AS changes,
            false AS geometry_changed,
            regexp_replace(tx.source, ' sha256:[0-9a-f]*$', '') AS file
        FROM network.audit_tx AS tx
        WHERE
            tx.operation = 'load'
            AND NOT EXISTS (SELECT FROM logged WHERE logged.change = 'created')
            AND (
                EXISTS (SELECT FROM logged)
                OR network.feature(feature_history.layer, feature_history.feature_id) IS NOT NULL
            )
        ORDER BY tx.at DESC
        LIMIT 1
    )

    SELECT e.at, e.actor, e.operation, e.change, e.changes, e.geometry_changed, e.file
    FROM (SELECT * FROM logged UNION ALL SELECT * FROM loaded) AS e
    ORDER BY e.seq DESC;
$$;

COMMENT ON FUNCTION network.feature_history(text, bigint) IS
'The Edit History of feature `feature_id` of `layer` (pipes, nodes, customers or zones), newest
first. One row per audit_log row: at, actor, operation (audit_tx: direct, load, admin, ...),
change (created / updated / deleted), changes ([{field, old, new}] as text, updates only; never
geom, version or length_m), geometry_changed. A feature the latest Load brought in (it has no
created row) ends with a row change = loaded, file = the loaded file name. Empty for an
unknown feature. Raises no rule codes; an unknown layer is invalid_parameter_value.';

-- migrate:down
DROP FUNCTION network.feature_history(text, bigint);
DROP FUNCTION network.feature(text, bigint);
DROP FUNCTION network.pipe_ref(bigint);
DROP FUNCTION network.node_ref(bigint);
DROP FUNCTION network.zone_ref(bigint);
