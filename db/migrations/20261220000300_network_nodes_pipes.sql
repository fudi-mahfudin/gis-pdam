-- migrate:up
-- S2: Nodes and Pipes with rules 2 (endpoints), 3 (degree), 9 (coded domains) and 12 (Asset Codes).

-- One supertype table; type-specific attributes are NULL on the other types.
CREATE TABLE network.nodes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version integer NOT NULL DEFAULT 1,
    asset_code text NOT NULL UNIQUE,
    node_type text NOT NULL,
    geom public.GEOMETRY (POINT, 32748) NOT NULL,
    asset_status text NOT NULL,
    installation_year integer,
    legacy_code text,
    notes text,
    -- Valve
    valve_kind text,
    normal_position text,
    operable boolean,
    -- Valve, Hydrant, Bulk Meter
    diameter_mm integer,
    -- Bulk Meter
    serial text,
    metered_zone_id bigint REFERENCES network.zones (id),
    -- Pump, Source (l/s)
    capacity_lps numeric,
    -- Pump
    head_m numeric,
    -- Reservoir
    capacity_m3 numeric,
    reservoir_type text,
    -- Source
    name text
);

COMMENT ON TABLE network.nodes IS
'Node (GLOSSARY.md): one table for every node type, with that type''s attributes.';

CREATE INDEX nodes_geom_idx ON network.nodes USING gist (geom);

CREATE TABLE network.pipes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version integer NOT NULL DEFAULT 1,
    asset_code text NOT NULL UNIQUE,
    geom public.GEOMETRY (LINESTRING, 32748) NOT NULL,
    start_node_id bigint NOT NULL REFERENCES network.nodes (id),
    end_node_id bigint NOT NULL REFERENCES network.nodes (id),
    pipe_class text NOT NULL,
    distribution_order text,
    material text NOT NULL,
    nominal_diameter_mm integer NOT NULL,
    asset_status text NOT NULL,
    installation_year integer,
    length_m double precision GENERATED ALWAYS AS (public.st_length(geom)) STORED,
    legacy_code text,
    notes text
);

COMMENT ON TABLE network.pipes IS
'Pipe (GLOSSARY.md) between its Start Node and End Node. length_m is derived from geom.';

CREATE INDEX pipes_geom_idx ON network.pipes USING gist (geom);
CREATE INDEX pipes_start_node_idx ON network.pipes (start_node_id);
CREATE INDEX pipes_end_node_idx ON network.pipes (end_node_id);

-- Rules 9 and 12 for Nodes.
CREATE FUNCTION network.nodes_check() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    allowed text[] := CASE NEW.node_type
        WHEN 'Valve' THEN ARRAY['valve_kind', 'normal_position', 'operable', 'diameter_mm']
        WHEN 'Hydrant' THEN ARRAY['diameter_mm']
        WHEN 'Bulk Meter' THEN ARRAY['diameter_mm', 'serial', 'metered_zone_id']
        WHEN 'Pump' THEN ARRAY['capacity_lps', 'head_m']
        WHEN 'Reservoir' THEN ARRAY['capacity_m3', 'reservoir_type']
        WHEN 'Source' THEN ARRAY['name', 'capacity_lps']
        ELSE ARRAY[]::text[]
    END;
    foreign_attribute text;
BEGIN
    PERFORM network.check_coded('node_type', NEW.node_type, true);
    PERFORM network.check_coded('asset_status', NEW.asset_status, true);
    PERFORM network.check_coded('valve_kind', NEW.valve_kind, NEW.node_type = 'Valve');
    PERFORM network.check_coded(
        'normal_position', NEW.normal_position, NEW.node_type = 'Valve'
    );
    PERFORM network.check_coded('reservoir_type', NEW.reservoir_type, false);
    IF NEW.node_type = 'Valve' AND NEW.operable IS NULL THEN
        PERFORM network.reject('INVALID_VALUE', 'operable is required on a Valve');
    END IF;

    SELECT attr.key INTO foreign_attribute
    FROM jsonb_each(to_jsonb(NEW)) AS attr
    WHERE attr.key IN (
        'valve_kind', 'normal_position', 'operable', 'diameter_mm', 'serial',
        'metered_zone_id', 'capacity_lps', 'head_m', 'capacity_m3', 'reservoir_type', 'name'
    )
    AND attr.value <> 'null'::jsonb
    AND attr.key <> ALL (allowed)
    LIMIT 1;
    IF foreign_attribute IS NOT NULL THEN
        PERFORM network.reject(
            'INVALID_VALUE', format('a %s has no %s', NEW.node_type, foreign_attribute)
        );
    END IF;

    IF TG_OP = 'INSERT' AND NEW.asset_code IS NULL THEN
        NEW.asset_code := network.next_asset_code(network.asset_code_prefix(NEW.node_type));
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER nodes_check
BEFORE INSERT OR UPDATE ON network.nodes
FOR EACH ROW EXECUTE FUNCTION network.nodes_check();

-- Rule 2: the Node an endpoint lies on (within 1 cm), locked, with the endpoint rewritten to it.
-- A NULL node id is taken from the Node at the endpoint, so a QGIS user can just digitise.
CREATE FUNCTION network.snap_endpoint(
    pipe public.geometry,
    vertex integer,
    node_id bigint,
    OUT snapped public.geometry,
    OUT node bigint
)
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    endpoint geometry := st_pointn(pipe, vertex);
    node_geom geometry;
BEGIN
    IF node_id IS NULL THEN
        SELECT n.id INTO node_id
        FROM network.nodes AS n
        WHERE st_dwithin(n.geom, endpoint, 0.01)
        ORDER BY n.geom <-> endpoint
        LIMIT 1;
    END IF;
    SELECT n.geom INTO node_geom FROM network.nodes AS n WHERE n.id = node_id FOR UPDATE;
    IF node_geom IS NULL OR NOT st_dwithin(node_geom, endpoint, 0.01) THEN
        PERFORM network.reject(
            'ENDPOINT_WITHOUT_NODE',
            format('the Pipe endpoint %s is not within 1 cm of its Node', st_astext(endpoint))
        );
    END IF;
    snapped := st_setpoint(pipe, CASE WHEN vertex = 1 THEN 0 ELSE -1 END, node_geom);
    node := node_id;
END;
$$;

-- Rules 2 and 9 and 12 for Pipes.
CREATE FUNCTION network.pipes_check() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
BEGIN
    PERFORM network.check_coded('pipe_class', NEW.pipe_class, true);
    PERFORM network.check_coded('distribution_order', NEW.distribution_order, false);
    PERFORM network.check_coded('material', NEW.material, true);
    PERFORM network.check_coded('nominal_diameter_mm', NEW.nominal_diameter_mm::text, true);
    PERFORM network.check_coded('asset_status', NEW.asset_status, true);
    IF (NEW.pipe_class = 'Distribution') <> (NEW.distribution_order IS NOT NULL) THEN
        PERFORM network.reject(
            'INVALID_VALUE', 'Distribution Order is required for exactly the Distribution Pipes'
        );
    END IF;

    IF TG_OP = 'INSERT'
        OR NEW.geom IS DISTINCT FROM OLD.geom
        OR NEW.start_node_id IS DISTINCT FROM OLD.start_node_id
        OR NEW.end_node_id IS DISTINCT FROM OLD.end_node_id THEN
        SELECT s.snapped, s.node INTO NEW.geom, NEW.start_node_id
        FROM network.snap_endpoint(NEW.geom, 1, NEW.start_node_id) AS s;
        SELECT s.snapped, s.node INTO NEW.geom, NEW.end_node_id
        FROM network.snap_endpoint(NEW.geom, st_npoints(NEW.geom), NEW.end_node_id) AS s;
    END IF;

    IF TG_OP = 'INSERT' AND NEW.asset_code IS NULL THEN
        NEW.asset_code := network.next_asset_code('PIP');
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER pipes_check
BEFORE INSERT OR UPDATE ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check();

-- Rule 3: the most Pipes a node type takes. The minimum is not enforced: a Node may lose its
-- Pipes for a while, and validation check 7 reports Nodes with no Pipes.
CREATE FUNCTION network.node_max_degree(node_type text) RETURNS integer
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT CASE
        WHEN node_type = 'Hydrant' THEN 1
        WHEN node_type IN ('Valve', 'Bulk Meter', 'Pump') THEN 2
    END;
$$;

COMMENT ON FUNCTION network.node_max_degree(text) IS
'Rule 3: the maximum number of Pipes on a Node of this type; NULL for no maximum.';

-- VOLATILE: a STABLE function would not see the rows its calling statement just wrote.
CREATE FUNCTION network.check_node_degree(node_id bigint) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    node_type text;
    degree integer;
BEGIN
    SELECT n.node_type INTO node_type FROM network.nodes AS n WHERE n.id = node_id;
    SELECT
        (SELECT count(*) FROM network.pipes AS p WHERE p.start_node_id = node_id)
        + (SELECT count(*) FROM network.pipes AS p WHERE p.end_node_id = node_id)
    INTO degree;
    IF degree > network.node_max_degree(node_type) THEN
        PERFORM network.reject(
            'NODE_DEGREE',
            format(
                'a %s takes at most %s Pipes, this one would have %s (a tee must be a Junction)',
                node_type, network.node_max_degree(node_type), degree
            )
        );
    END IF;
END;
$$;

COMMENT ON FUNCTION network.check_node_degree(bigint) IS
'Rule 3: raises NODE_DEGREE if Node `node_id` has more Pipes than its type allows.';

-- AFTER, so the count includes the row being written. pipes_check has locked both Nodes.
CREATE FUNCTION network.pipes_check_degree() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM network.check_node_degree(NEW.start_node_id);
    PERFORM network.check_node_degree(NEW.end_node_id);
    RETURN NULL;
END;
$$;

CREATE TRIGGER pipes_check_degree
AFTER INSERT OR UPDATE OF start_node_id, end_node_id ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check_degree();

CREATE FUNCTION network.nodes_check_degree() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM network.check_node_degree(NEW.id);
    RETURN NULL;
END;
$$;

CREATE TRIGGER nodes_check_degree
AFTER UPDATE OF node_type ON network.nodes
FOR EACH ROW EXECUTE FUNCTION network.nodes_check_degree();

-- migrate:down
DROP TABLE network.pipes;
DROP FUNCTION network.pipes_check_degree();
DROP FUNCTION network.nodes_check_degree();
DROP FUNCTION network.check_node_degree(bigint);
DROP FUNCTION network.node_max_degree(text);
DROP FUNCTION network.pipes_check();
DROP FUNCTION network.snap_endpoint(public.geometry, integer, bigint);
DROP TABLE network.nodes;
DROP FUNCTION network.nodes_check();
