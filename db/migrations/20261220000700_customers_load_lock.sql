-- migrate:up
-- S5a: the Customer trigger takes no lock per row when its writer already holds the table
-- against every other writer, so the Load can insert every Customer in one transaction.

-- VOLATILE: the locks held change within the transaction.
CREATE FUNCTION network.excludes_other_writers(rel regclass) RETURNS boolean
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    -- The lock modes that conflict with ROW EXCLUSIVE, which every INSERT/UPDATE/DELETE takes.
    SELECT EXISTS (
        SELECT FROM pg_locks AS l
        WHERE l.locktype = 'relation'
            AND l.relation = rel
            AND l.pid = pg_backend_pid()
            AND l.granted
            AND l.mode IN (
                'ShareLock', 'ShareRowExclusiveLock', 'ExclusiveLock', 'AccessExclusiveLock'
            )
    );
$$;

COMMENT ON FUNCTION network.excludes_other_writers(regclass) IS
'True if this transaction holds a lock on `rel` that no concurrent writer can share.';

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

-- migrate:down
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

DROP FUNCTION network.excludes_other_writers(regclass);
