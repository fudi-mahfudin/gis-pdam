-- migrate:up
-- S9: the nearest eligible Pipe (Add Customer's pre-fill, the Reassign hint) and the fix for
-- PIPE_HAS_CUSTOMERS / PIPE_HAS_ACTIVE_CUSTOMERS: move a Pipe's Customers to the nearest
-- eligible Pipe other than it, within 50 m, in one transaction (ui.md § Rejection banner).

-- A Pipe a Customer may be attached to whatever its Customer Status: Distribution or Service
-- (§ Relationships) and In Service (rule 7).
CREATE FUNCTION network.nearest_pipe(at public.geometry, excluded_pipe_id bigint)
RETURNS TABLE (pipe_id bigint, asset_code text, distance_m double precision)
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT p.id, p.asset_code, st_distance(p.geom, at)
    FROM network.pipes AS p
    WHERE
        p.pipe_class IN ('Distribution', 'Service')
        AND p.asset_status = 'In Service'
        AND p.id IS DISTINCT FROM excluded_pipe_id
    -- The index orders by bounding box; the exact distance breaks ties among the first few.
    ORDER BY p.geom <-> at, st_distance(p.geom, at), p.id
    LIMIT 1;
$$;

COMMENT ON FUNCTION network.nearest_pipe(public.geometry, bigint) IS
'The eligible Pipe nearest the point `at` (EPSG:32748): Distribution or Service, In Service, and
not `excluded_pipe_id` (NULL excludes none), as one row (pipe_id, asset_code, distance_m), or no
row if there is none. Any distance; the 50 m limit is move_customers_to_nearest()''s. Raises no
rule codes.';

-- Customers as the dock tables list them (the shape of network.analysis_customers()).
CREATE FUNCTION network.customer_rows(customer_ids bigint[]) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog, public
AS $$
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'id', c.id,
        'nomor_sambungan', c.nomor_sambungan,
        'name', c.name,
        'address', c.address,
        'golongan_tarif', g.code,
        'customer_status', c.customer_status,
        'pipe', jsonb_build_object('id', p.id, 'asset_code', p.asset_code),
        'lon', st_x(st_transform(c.geom, 4326)),
        'lat', st_y(st_transform(c.geom, 4326))
    ) ORDER BY c.nomor_sambungan), '[]')
    FROM network.customers AS c
    INNER JOIN network.pipes AS p ON c.pipe_id = p.id
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    WHERE c.id = ANY(customer_ids);
$$;

COMMENT ON FUNCTION network.customer_rows(bigint[]) IS
'The Customers `customer_ids` as [{id, nomor_sambungan, name, address, golongan_tarif (code),
customer_status, pipe {id, asset_code}, lon, lat}] (EPSG:4326) ordered by Nomor Sambungan.
Raises no rule codes.';

CREATE FUNCTION network.pipe_customers(pipe_id bigint) RETURNS jsonb
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT network.customer_rows(
        ARRAY(SELECT c.id FROM network.customers AS c WHERE c.pipe_id = pipe_customers.pipe_id)
    );
$$;

COMMENT ON FUNCTION network.pipe_customers(bigint) IS
'Every Customer on Pipe `pipe_id`, whatever its Customer Status, as network.customer_rows():
the Show Customers dock tab. Raises no rule codes.';

CREATE FUNCTION network.move_customers_to_nearest(pipe_id bigint) RETURNS jsonb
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

COMMENT ON FUNCTION network.move_customers_to_nearest(bigint) IS
'Move every Customer on Pipe `pipe_id` to the eligible Pipe nearest it other than this one
(network.nearest_pipe), in one transaction labelled move-customers: the fix for
PIPE_HAS_CUSTOMERS and PIPE_HAS_ACTIVE_CUSTOMERS, after which the caller retries its operation
in the same transaction. Returns {moved, change_set}: moved as network.customer_rows() (pipe =
the new Pipe) plus from_pipe {id, asset_code} and distance_m; change_set (network.change_set)
lists them as updated, with feature = the Pipe. Raises FEATURE_NOT_FOUND, and NO_PIPE_NEARBY
naming every Customer with no eligible Pipe within 50 m (then nothing moves).';

-- migrate:down
DROP FUNCTION network.move_customers_to_nearest(bigint);
DROP FUNCTION network.pipe_customers(bigint);
DROP FUNCTION network.customer_rows(bigint[]);
DROP FUNCTION network.nearest_pipe(public.geometry, bigint);
