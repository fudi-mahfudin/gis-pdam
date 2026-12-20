-- migrate:up
-- S2: no Zone overlap (rule 8), and Customers (Pipe Class, Nomor Sambungan, coded domains).

CREATE INDEX zones_geom_idx ON network.zones USING gist (geom);

CREATE FUNCTION network.zones_check() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    overlapped text;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.geom IS NOT DISTINCT FROM OLD.geom THEN
        RETURN NEW;
    END IF;
    -- Serialise Zone geometry writes, so two concurrent writes cannot both miss the overlap.
    PERFORM pg_advisory_xact_lock('network.zones'::regclass::oid::bigint);
    SELECT z.code INTO overlapped
    FROM network.zones AS z
    WHERE z.id IS DISTINCT FROM NEW.id
        AND z.geom && NEW.geom
        -- Interiors intersect; Zones that only share a boundary are fine.
        AND st_relate(z.geom, NEW.geom, 'T********')
    LIMIT 1;
    IF overlapped IS NOT NULL THEN
        PERFORM network.reject(
            'ZONE_OVERLAP', format('Zone %s overlaps Zone %s', NEW.code, overlapped)
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER zones_check
BEFORE INSERT OR UPDATE ON network.zones
FOR EACH ROW EXECUTE FUNCTION network.zones_check();

CREATE TABLE network.customers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version integer NOT NULL DEFAULT 1,
    nomor_sambungan text NOT NULL UNIQUE,
    geom public.GEOMETRY (POINT, 32748) NOT NULL,
    name text,
    address text,
    golongan_tarif_id bigint REFERENCES network.golongan_tarif (id),
    customer_status text NOT NULL,
    connection_date date,
    meter_serial text,
    meter_size text,
    meter_brand text,
    meter_installation_year integer,
    pipe_id bigint NOT NULL REFERENCES network.pipes (id),
    legacy_code text,
    notes text
);

COMMENT ON TABLE network.customers IS
'Customer (GLOSSARY.md): a metered connection, a point at its meter, on exactly one Pipe.';

CREATE INDEX customers_geom_idx ON network.customers USING gist (geom);
CREATE INDEX customers_pipe_idx ON network.customers (pipe_id);

CREATE FUNCTION network.customers_check() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    pipe_class text;
BEGIN
    PERFORM network.check_coded('customer_status', NEW.customer_status, true);
    PERFORM network.check_coded('meter_size', NEW.meter_size, false);

    IF TG_OP = 'INSERT' OR NEW.nomor_sambungan IS DISTINCT FROM OLD.nomor_sambungan THEN
        -- Serialise writers of one Nomor Sambungan, so the second sees the first and is
        -- rejected with the rule code rather than the unique index's bare error.
        PERFORM pg_advisory_xact_lock(
            'network.customers'::regclass::oid::integer, hashtext(NEW.nomor_sambungan)
        );
        IF EXISTS (
            SELECT FROM network.customers AS c
            WHERE c.nomor_sambungan = NEW.nomor_sambungan AND c.id IS DISTINCT FROM NEW.id
        ) THEN
            PERFORM network.reject(
                'NOMOR_SAMBUNGAN_TAKEN',
                format('Nomor Sambungan %s is already taken', NEW.nomor_sambungan)
            );
        END IF;
    END IF;

    IF TG_OP = 'INSERT' OR NEW.pipe_id IS DISTINCT FROM OLD.pipe_id THEN
        SELECT p.pipe_class INTO pipe_class
        FROM network.pipes AS p WHERE p.id = NEW.pipe_id
        FOR SHARE;
        IF pipe_class = 'Transmission' THEN
            PERFORM network.reject(
                'CUSTOMER_PIPE_CLASS', 'a Customer must be on a Distribution or Service Pipe'
            );
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER customers_check
BEFORE INSERT OR UPDATE ON network.customers
FOR EACH ROW EXECUTE FUNCTION network.customers_check();

CREATE FUNCTION network.pipes_check_customers() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    IF NEW.pipe_class = 'Transmission'
        AND EXISTS (SELECT FROM network.customers AS c WHERE c.pipe_id = NEW.id) THEN
        PERFORM network.reject(
            'CUSTOMER_PIPE_CLASS', 'a Pipe with Customers cannot be a Transmission Pipe'
        );
    END IF;
    RETURN NULL;
END;
$$;

CREATE TRIGGER pipes_check_customers
AFTER UPDATE OF pipe_class ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check_customers();

-- migrate:down
DROP TRIGGER pipes_check_customers ON network.pipes;
DROP FUNCTION network.pipes_check_customers();
DROP TABLE network.customers;
DROP FUNCTION network.customers_check();
DROP TRIGGER zones_check ON network.zones;
DROP FUNCTION network.zones_check();
DROP INDEX network.zones_geom_idx;
