-- migrate:up
-- S15: the same *_filtered functions, but a field the spec leaves out costs no call of
-- network.filter_match (a non-inlinable call per feature and field). Reports filter the whole
-- network, so this was most of a Zone Summary's time. Behaviour is unchanged.

CREATE OR REPLACE FUNCTION network.pipes_filtered(spec jsonb) RETURNS SETOF network.pipes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('pipes', spec);
    RETURN QUERY
    SELECT p.*
    FROM network.pipes AS p
    WHERE
        (
            NOT spec ? 'pipe_class'
            OR network.filter_match(spec, 'pipe_class', to_jsonb(p.pipe_class))
        )
        AND (
            NOT spec ? 'distribution_order'
            OR network.filter_match(spec, 'distribution_order', to_jsonb(p.distribution_order))
        )
        AND (
            NOT spec ? 'material'
            OR network.filter_match(spec, 'material', to_jsonb(p.material))
        )
        AND (
            NOT spec ? 'nominal_diameter'
            OR network.filter_match(spec, 'nominal_diameter', to_jsonb(p.nominal_diameter_mm))
        )
        AND (
            NOT spec ? 'installation_year'
            OR network.filter_match(spec, 'installation_year', to_jsonb(p.installation_year))
        )
        AND (
            NOT spec ? 'asset_status'
            OR network.filter_match(spec, 'asset_status', to_jsonb(p.asset_status))
        )
        -- The derived Zone costs a spatial lookup per Pipe: only when the spec asks for it.
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.pipe_zone_id(p.geom))
            )
            ELSE true
        END;
END;
$$;

CREATE OR REPLACE FUNCTION network.typed_nodes_filtered(
    layer text, node_type text, spec jsonb
) RETURNS SETOF network.nodes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec(layer, spec);
    RETURN QUERY
    SELECT n.*
    FROM network.nodes AS n
    WHERE
        n.node_type = typed_nodes_filtered.node_type
        AND (
            NOT spec ? 'asset_status'
            OR network.filter_match(spec, 'asset_status', to_jsonb(n.asset_status))
        )
        AND (
            NOT spec ? 'valve_kind'
            OR network.filter_match(spec, 'valve_kind', to_jsonb(n.valve_kind))
        )
        AND (
            NOT spec ? 'normal_position'
            OR network.filter_match(spec, 'normal_position', to_jsonb(n.normal_position))
        )
        AND (
            NOT spec ? 'operable'
            OR network.filter_match(spec, 'operable', to_jsonb(n.operable))
        )
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(n.geom))
            )
            ELSE true
        END;
END;
$$;

CREATE OR REPLACE FUNCTION network.customers_filtered(spec jsonb) RETURNS SETOF network.customers
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('customers', spec);
    RETURN QUERY
    SELECT c.*
    FROM network.customers AS c
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    WHERE
        (
            NOT spec ? 'customer_status'
            OR network.filter_match(spec, 'customer_status', to_jsonb(c.customer_status))
        )
        AND (
            NOT spec ? 'golongan_tarif'
            OR network.filter_match(spec, 'golongan_tarif', to_jsonb(g.code))
        )
        AND (
            NOT spec ? 'kelompok'
            OR network.filter_match(spec, 'kelompok', to_jsonb(g.kelompok))
        )
        AND (
            NOT spec ? 'meter_size'
            OR network.filter_match(spec, 'meter_size', to_jsonb(c.meter_size))
        )
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(c.geom))
            )
            ELSE true
        END;
END;
$$;

-- migrate:down
CREATE OR REPLACE FUNCTION network.pipes_filtered(spec jsonb) RETURNS SETOF network.pipes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('pipes', spec);
    RETURN QUERY
    SELECT p.*
    FROM network.pipes AS p
    WHERE
        network.filter_match(spec, 'pipe_class', to_jsonb(p.pipe_class))
        AND network.filter_match(spec, 'distribution_order', to_jsonb(p.distribution_order))
        AND network.filter_match(spec, 'material', to_jsonb(p.material))
        AND network.filter_match(spec, 'nominal_diameter', to_jsonb(p.nominal_diameter_mm))
        AND network.filter_match(spec, 'installation_year', to_jsonb(p.installation_year))
        AND network.filter_match(spec, 'asset_status', to_jsonb(p.asset_status))
        -- The derived Zone costs a spatial lookup per Pipe: only when the spec asks for it.
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.pipe_zone_id(p.geom))
            )
            ELSE true
        END;
END;
$$;

CREATE OR REPLACE FUNCTION network.typed_nodes_filtered(
    layer text, node_type text, spec jsonb
) RETURNS SETOF network.nodes
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec(layer, spec);
    RETURN QUERY
    SELECT n.*
    FROM network.nodes AS n
    WHERE
        n.node_type = typed_nodes_filtered.node_type
        AND network.filter_match(spec, 'asset_status', to_jsonb(n.asset_status))
        AND network.filter_match(spec, 'valve_kind', to_jsonb(n.valve_kind))
        AND network.filter_match(spec, 'normal_position', to_jsonb(n.normal_position))
        AND network.filter_match(spec, 'operable', to_jsonb(n.operable))
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(n.geom))
            )
            ELSE true
        END;
END;
$$;

CREATE OR REPLACE FUNCTION network.customers_filtered(spec jsonb) RETURNS SETOF network.customers
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_filter_spec('customers', spec);
    RETURN QUERY
    SELECT c.*
    FROM network.customers AS c
    LEFT JOIN network.golongan_tarif AS g ON c.golongan_tarif_id = g.id
    WHERE
        network.filter_match(spec, 'customer_status', to_jsonb(c.customer_status))
        AND network.filter_match(spec, 'golongan_tarif', to_jsonb(g.code))
        AND network.filter_match(spec, 'kelompok', to_jsonb(g.kelompok))
        AND network.filter_match(spec, 'meter_size', to_jsonb(c.meter_size))
        AND CASE
            WHEN spec ? 'zone' THEN network.filter_match(
                spec, 'zone',
                (SELECT to_jsonb(zn.code) FROM network.zones AS zn
                WHERE zn.id = network.point_zone_id(c.geom))
            )
            ELSE true
        END;
END;
$$;
