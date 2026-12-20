-- migrate:up
-- S9: editing Customers: Add Customer, the form's Save, Move (the Pipe stays), Reassign and
-- Delete. Each returns a change set; rules 7, the Pipe Class relationship and the Nomor
-- Sambungan checks come from network.customers_check().

-- Rule 11 for a Customer: lock it and check the version the client saw.
CREATE FUNCTION network.lock_customer(customer_id bigint, customer_version integer) RETURNS void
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

-- The editor's Customer attributes as network.customers columns: the Golongan Tarif by its code
-- (golongan_tarif) becomes golongan_tarif_id, and a Nomor Sambungan must not be empty.
CREATE FUNCTION network.customer_columns(attrs jsonb) RETURNS jsonb
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
DECLARE
    tarif_id bigint;
BEGIN
    PERFORM network.check_editable(
        attrs,
        ARRAY[
            'nomor_sambungan', 'name', 'address', 'golongan_tarif', 'customer_status',
            'connection_date', 'meter_serial', 'meter_size', 'meter_brand',
            'meter_installation_year', 'pipe_id', 'legacy_code', 'notes'
        ]
    );
    IF attrs ? 'nomor_sambungan' AND coalesce(btrim(attrs ->> 'nomor_sambungan'), '') = '' THEN
        PERFORM network.reject('NOMOR_SAMBUNGAN_MISSING', 'Nomor Sambungan is required');
    END IF;
    IF attrs ? 'golongan_tarif' THEN
        IF attrs ->> 'golongan_tarif' IS NOT NULL THEN
            SELECT g.id INTO tarif_id
            FROM network.golongan_tarif AS g WHERE g.code = attrs ->> 'golongan_tarif';
            IF NOT FOUND THEN
                PERFORM network.reject(
                    'INVALID_VALUE',
                    format('%s is not a Golongan Tarif', attrs ->> 'golongan_tarif')
                );
            END IF;
        END IF;
        attrs := attrs - 'golongan_tarif' || jsonb_build_object('golongan_tarif_id', tarif_id);
    END IF;
    RETURN attrs;
END;
$$;

CREATE FUNCTION network.create_customer(customer jsonb, at public.geometry) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    added network.customers;
BEGIN
    PERFORM set_config('app.operation', 'create-customer', true);
    customer := network.customer_columns(customer || jsonb_build_object(
        'nomor_sambungan', customer -> 'nomor_sambungan'
    ));
    added := jsonb_populate_record(NULL::network.customers, customer);
    INSERT INTO network.customers (
        nomor_sambungan, geom, name, address, golongan_tarif_id, customer_status,
        connection_date, meter_serial, meter_size, meter_brand, meter_installation_year,
        pipe_id, legacy_code, notes
    ) VALUES (
        btrim(added.nomor_sambungan), at, added.name, added.address, added.golongan_tarif_id,
        added.customer_status, added.connection_date, added.meter_serial, added.meter_size,
        added.meter_brand, added.meter_installation_year, added.pipe_id, added.legacy_code,
        added.notes
    ) RETURNING id INTO added.id;
    RETURN network.change_set(
        jsonb_build_object('created', jsonb_build_object('customers', jsonb_build_array(added.id))),
        'customers',
        added.id
    );
END;
$$;

COMMENT ON FUNCTION network.create_customer(jsonb, public.geometry) IS
'Add Customer: a new Customer at its meter `at` (EPSG:32748) with the attributes `customer` as
network.customers columns, except the Golongan Tarif by its code (golongan_tarif). One
transaction labelled create-customer. Returns the change set (network.change_set) with feature
= the Customer. Raises NOMOR_SAMBUNGAN_MISSING, NOMOR_SAMBUNGAN_TAKEN, INVALID_VALUE,
CUSTOMER_PIPE_CLASS and CUSTOMER_PIPE_STATUS (rule 7).';

CREATE FUNCTION network.update_customer(
    customer_id bigint, customer_version integer, attrs jsonb, at public.geometry
) RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    saved network.customers;
BEGIN
    PERFORM set_config(
        'app.operation', CASE WHEN at IS NULL THEN 'edit' ELSE 'move-customer' END, true
    );
    attrs := network.customer_columns(attrs);
    PERFORM network.lock_customer(customer_id, customer_version);
    SELECT * INTO saved FROM network.customers AS c WHERE c.id = customer_id;
    saved := jsonb_populate_record(saved, attrs);
    -- A moved Customer keeps its Pipe (ui.md § Move): Reassign is a separate save.
    UPDATE network.customers AS c SET
        geom = coalesce(at, c.geom),
        nomor_sambungan = btrim(saved.nomor_sambungan),
        name = saved.name,
        address = saved.address,
        golongan_tarif_id = saved.golongan_tarif_id,
        customer_status = saved.customer_status,
        connection_date = saved.connection_date,
        meter_serial = saved.meter_serial,
        meter_size = saved.meter_size,
        meter_brand = saved.meter_brand,
        meter_installation_year = saved.meter_installation_year,
        pipe_id = saved.pipe_id,
        legacy_code = saved.legacy_code,
        notes = saved.notes
    WHERE c.id = customer_id;
    RETURN network.change_set(
        jsonb_build_object(
            'updated', jsonb_build_object('customers', jsonb_build_array(customer_id))
        ),
        'customers',
        customer_id
    );
END;
$$;

COMMENT ON FUNCTION network.update_customer(bigint, integer, jsonb, public.geometry) IS
'Save Customer `customer_id`, whose version the client saw as `customer_version`: `attrs` holds
the attributes to change as in network.create_customer() (a key set to null clears it; pipe_id
is Reassign), `at` its new point (EPSG:32748) or NULL to keep it; a moved Customer keeps its
Pipe. One transaction labelled edit, or move-customer when `at` is given. Returns the change set
(network.change_set) with feature = the Customer. Raises FEATURE_NOT_FOUND, STALE_VERSION,
INVALID_VALUE (a read-only field, an unknown Golongan Tarif, a coded value outside its domain),
NOMOR_SAMBUNGAN_MISSING, NOMOR_SAMBUNGAN_TAKEN, CUSTOMER_PIPE_CLASS and CUSTOMER_PIPE_STATUS.';

CREATE FUNCTION network.delete_customer(customer_id bigint, customer_version integer)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM set_config('app.operation', 'delete-customer', true);
    PERFORM network.lock_customer(customer_id, customer_version);
    DELETE FROM network.customers AS c WHERE c.id = customer_id;
    RETURN network.change_set(
        jsonb_build_object(
            'deleted', jsonb_build_object('customers', jsonb_build_array(customer_id))
        ),
        'customers',
        customer_id
    );
END;
$$;

COMMENT ON FUNCTION network.delete_customer(bigint, integer) IS
'Delete Customer `customer_id`, whose version the client saw as `customer_version`, in one
transaction labelled delete-customer. Returns the change set (network.change_set) with feature =
the deleted Customer. Raises FEATURE_NOT_FOUND and STALE_VERSION.';

-- The Move tool picks Customers too (ui.md § Move), so the editor loads them with the viewport.
CREATE OR REPLACE FUNCTION network.edit_features(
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
        WHEN 'customers' THEN
            found := ARRAY(SELECT c.id FROM network.customers AS c WHERE c.geom && box);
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
'The Pipes, Nodes or Customers (layer pipes, nodes, customers) whose bounding box meets the
lon/lat bbox, as a GeoJSON FeatureCollection of network.edit_feature(): the snapping index and
the Move and Delete tools of Edit Mode (ADR 0004). Raises no rule codes.';

-- migrate:down
CREATE OR REPLACE FUNCTION network.edit_features(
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
DROP FUNCTION network.delete_customer(bigint, integer);
DROP FUNCTION network.update_customer(bigint, integer, jsonb, public.geometry);
DROP FUNCTION network.create_customer(jsonb, public.geometry);
DROP FUNCTION network.customer_columns(jsonb);
DROP FUNCTION network.lock_customer(bigint, integer);
