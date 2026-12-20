-- migrate:up
-- S2: version on every feature table, audit_log + audit_tx, and the DB roles.

-- Roles are cluster-wide, so they may already exist from another database on this server.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'network_viewer') THEN
        CREATE ROLE network_viewer NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'network_editor') THEN
        CREATE ROLE network_editor NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'network_loader') THEN
        CREATE ROLE network_loader NOLOGIN;
    END IF;
END;
$$;

COMMENT ON ROLE network_viewer IS 'Reads schema network.';
COMMENT ON ROLE network_editor IS
'Writes the network feature tables (through their triggers) and reads the logs.';
COMMENT ON ROLE network_loader IS
'The Load: a network_editor that may skip per-row audit (app.skip_audit) and write staging.';

GRANT network_editor TO network_loader;

CREATE TABLE network.audit_tx (
    txid bigint PRIMARY KEY,
    actor text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(),
    operation text NOT NULL,
    source text
);

COMMENT ON TABLE network.audit_tx IS
'One row per writing transaction, labelling it: app.operation (insert-node, delete-pipe, edit,
load, ...) or direct for QGIS/DBeaver writes. source: e.g. the loaded file and its SHA-256.';

CREATE TABLE network.audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name text NOT NULL,
    feature_id bigint NOT NULL,
    op text NOT NULL CHECK (op IN ('I', 'U', 'D')),
    actor text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(),
    txid bigint NOT NULL REFERENCES network.audit_tx (txid),
    old jsonb,
    new jsonb
);

COMMENT ON TABLE network.audit_log IS
'One row per written feature row, geometry included (as GeoJSON). Append-only, kept forever.';

CREATE INDEX audit_log_feature_idx ON network.audit_log (table_name, feature_id);
CREATE INDEX audit_log_txid_idx ON network.audit_log (txid);

CREATE FUNCTION network.audit_row() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog, public
AS $$
DECLARE
    -- After a session has once set app.user, it reads '' rather than NULL in later transactions.
    actor text := coalesce(nullif(current_setting('app.user', true), ''), current_user);
    tx bigint := pg_current_xact_id()::text::bigint;
BEGIN
    -- Any session may set a custom setting, so the role is checked here (rule: loader only).
    IF current_setting('app.skip_audit', true) = 'on' THEN
        IF pg_has_role(current_user, 'network_loader', 'MEMBER') THEN
            RETURN NULL;
        END IF;
        RAISE EXCEPTION USING
            ERRCODE = 'insufficient_privilege',
            MESSAGE = 'only network_loader may skip the audit (app.skip_audit)';
    END IF;

    INSERT INTO network.audit_tx (txid, actor, operation)
    VALUES (tx, actor, coalesce(nullif(current_setting('app.operation', true), ''), 'direct'))
    ON CONFLICT (txid) DO NOTHING;

    INSERT INTO network.audit_log (table_name, feature_id, op, actor, txid, old, new)
    VALUES (
        TG_TABLE_NAME,
        CASE WHEN TG_OP = 'DELETE' THEN OLD.id ELSE NEW.id END,
        left(TG_OP, 1),
        actor,
        tx,
        CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END,
        CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END
    );
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION network.audit_row() IS
'AFTER row trigger on every network feature table: writes audit_log (old/new as jsonb) and the
transaction''s audit_tx. actor = app.user, else current_user. operation = app.operation, else
direct. Skipped when app.skip_audit = on and the role is network_loader; any other role setting
it is rejected with insufficient_privilege.';

-- network.zones has had zones_bump_version since S1.
CREATE TRIGGER nodes_bump_version
BEFORE UPDATE ON network.nodes
FOR EACH ROW EXECUTE FUNCTION network.bump_version();

CREATE TRIGGER pipes_bump_version
BEFORE UPDATE ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.bump_version();

CREATE TRIGGER customers_bump_version
BEFORE UPDATE ON network.customers
FOR EACH ROW EXECUTE FUNCTION network.bump_version();

CREATE TRIGGER golongan_tarif_bump_version
BEFORE UPDATE ON network.golongan_tarif
FOR EACH ROW EXECUTE FUNCTION network.bump_version();

CREATE TRIGGER nodes_audit
AFTER INSERT OR UPDATE OR DELETE ON network.nodes
FOR EACH ROW EXECUTE FUNCTION network.audit_row();

CREATE TRIGGER pipes_audit
AFTER INSERT OR UPDATE OR DELETE ON network.pipes
FOR EACH ROW EXECUTE FUNCTION network.audit_row();

CREATE TRIGGER customers_audit
AFTER INSERT OR UPDATE OR DELETE ON network.customers
FOR EACH ROW EXECUTE FUNCTION network.audit_row();

CREATE TRIGGER zones_audit
AFTER INSERT OR UPDATE OR DELETE ON network.zones
FOR EACH ROW EXECUTE FUNCTION network.audit_row();

CREATE TRIGGER golongan_tarif_audit
AFTER INSERT OR UPDATE OR DELETE ON network.golongan_tarif
FOR EACH ROW EXECUTE FUNCTION network.audit_row();

-- Grants. The triggers run as the writer, so the editor needs INSERT (but never UPDATE or
-- DELETE) on the logs, and row locks on the Nodes and Pipes it writes against.
GRANT USAGE ON SCHEMA network TO network_viewer, network_editor;
GRANT SELECT ON ALL TABLES IN SCHEMA network TO network_viewer, network_editor;
GRANT INSERT, UPDATE, DELETE
ON network.nodes, network.pipes, network.customers, network.zones, network.golongan_tarif
TO network_editor;
GRANT INSERT ON network.audit_log, network.audit_tx TO network_editor;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA network TO network_editor;
ALTER DEFAULT PRIVILEGES IN SCHEMA network
GRANT SELECT ON TABLES TO network_viewer, network_editor;

-- migrate:down
ALTER DEFAULT PRIVILEGES IN SCHEMA network
REVOKE SELECT ON TABLES FROM network_viewer, network_editor;
REVOKE ALL ON ALL TABLES IN SCHEMA network FROM network_viewer, network_editor;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA network FROM network_editor;
REVOKE USAGE ON SCHEMA network FROM network_viewer, network_editor;
DROP TRIGGER golongan_tarif_audit ON network.golongan_tarif;
DROP TRIGGER zones_audit ON network.zones;
DROP TRIGGER customers_audit ON network.customers;
DROP TRIGGER pipes_audit ON network.pipes;
DROP TRIGGER nodes_audit ON network.nodes;
DROP TRIGGER golongan_tarif_bump_version ON network.golongan_tarif;
DROP TRIGGER customers_bump_version ON network.customers;
DROP TRIGGER pipes_bump_version ON network.pipes;
DROP TRIGGER nodes_bump_version ON network.nodes;
DROP FUNCTION network.audit_row();
DROP TABLE network.audit_log;
DROP TABLE network.audit_tx;
