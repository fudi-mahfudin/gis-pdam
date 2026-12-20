-- migrate:up
-- S9: rule 7, both ways. Active and Temporarily Closed Customers must be on an In Service Pipe
-- (CUSTOMER_PIPE_STATUS), and a Pipe cannot leave service while they remain on it
-- (PIPE_HAS_ACTIVE_CUSTOMERS). Disconnected Customers may be on any Pipe.

-- The Customer Statuses that need water, so need an In Service Pipe (rule 7).
CREATE FUNCTION network.customer_needs_service(customer_status text) RETURNS boolean
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT customer_status IN ('Active', 'Temporarily Closed');
$$;

COMMENT ON FUNCTION network.customer_needs_service(text) IS
'Rule 7: true for the Customer Statuses (Active, Temporarily Closed) that must be on an In
Service Pipe. Raises no rule codes.';

CREATE OR REPLACE FUNCTION network.customers_check() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    pipe network.pipes;
BEGIN
    PERFORM network.check_coded('customer_status', NEW.customer_status, true);
    PERFORM network.check_coded('meter_size', NEW.meter_size, false);

    IF TG_OP = 'INSERT' OR NEW.nomor_sambungan IS DISTINCT FROM OLD.nomor_sambungan THEN
        -- Serialise writers of one Nomor Sambungan, so the second sees the first and is
        -- rejected with the rule code rather than the unique index's bare error. A writer
        -- that already excludes every other one (the Load) needs no lock per Nomor Sambungan:
        -- one per row would fill the lock table ("out of shared memory").
        IF NOT network.excludes_other_writers('network.customers') THEN
            PERFORM pg_advisory_xact_lock(
                'network.customers'::regclass::oid::integer, hashtext(NEW.nomor_sambungan)
            );
        END IF;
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

    IF TG_OP = 'INSERT'
        OR NEW.pipe_id IS DISTINCT FROM OLD.pipe_id
        OR NEW.customer_status IS DISTINCT FROM OLD.customer_status THEN
        -- FOR SHARE: the Pipe cannot change class or status until this write commits, and
        -- a write that changed it first is seen here.
        SELECT * INTO pipe FROM network.pipes AS p WHERE p.id = NEW.pipe_id FOR SHARE;
        IF pipe.pipe_class = 'Transmission' THEN
            PERFORM network.reject(
                'CUSTOMER_PIPE_CLASS', 'a Customer must be on a Distribution or Service Pipe'
            );
        END IF;
        IF network.customer_needs_service(NEW.customer_status)
            AND pipe.asset_status <> 'In Service' THEN
            PERFORM network.reject(
                'CUSTOMER_PIPE_STATUS',
                format(
                    'Customer %s is %s, so its Pipe must be In Service (Pipe %s is %s)',
                    NEW.nomor_sambungan, NEW.customer_status, pipe.asset_code, pipe.asset_status
                ),
                ARRAY[pipe.id]
            );
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION network.pipes_check_customers() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
DECLARE
    remaining integer;
BEGIN
    IF NEW.pipe_class = 'Transmission'
        AND EXISTS (SELECT FROM network.customers AS c WHERE c.pipe_id = NEW.id) THEN
        PERFORM network.reject(
            'CUSTOMER_PIPE_CLASS', 'a Pipe with Customers cannot be a Transmission Pipe'
        );
    END IF;
    IF NEW.asset_status <> 'In Service' AND OLD.asset_status IS DISTINCT FROM NEW.asset_status THEN
        SELECT count(*) INTO remaining FROM network.customers AS c
        WHERE c.pipe_id = NEW.id AND network.customer_needs_service(c.customer_status);
        IF remaining > 0 THEN
            PERFORM network.reject(
                'PIPE_HAS_ACTIVE_CUSTOMERS',
                format(
                    'Pipe %s cannot be %s: %s Active or Temporarily Closed Customers remain on it',
                    NEW.asset_code, NEW.asset_status, remaining
                ),
                ARRAY[NEW.id]
            );
        END IF;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER pipes_check_customers ON network.pipes;
CREATE TRIGGER pipes_check_customers
AFTER UPDATE OF pipe_class, asset_status ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check_customers();

-- migrate:down
DROP TRIGGER pipes_check_customers ON network.pipes;
CREATE TRIGGER pipes_check_customers
AFTER UPDATE OF pipe_class ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.pipes_check_customers();

CREATE OR REPLACE FUNCTION network.pipes_check_customers() RETURNS trigger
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

CREATE OR REPLACE FUNCTION network.customers_check() RETURNS trigger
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
        IF NOT network.excludes_other_writers('network.customers') THEN
            PERFORM pg_advisory_xact_lock(
                'network.customers'::regclass::oid::integer, hashtext(NEW.nomor_sambungan)
            );
        END IF;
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

DROP FUNCTION network.customer_needs_service(text);
