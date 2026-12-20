-- migrate:up
-- Issue 21: a Load whose file repeats an Asset Code is rejected with ASSET_CODE_TAKEN naming
-- the second row, not with the unique index's bare error. The Load holds every feature table
-- against other writers, so the check cannot race.

CREATE OR REPLACE FUNCTION network.check_loaded_asset_code(code text, prefix text) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    IF code IS NOT NULL AND prefix IS NOT NULL AND code !~ ('^' || prefix || '-[0-9]{6}$') THEN
        PERFORM network.reject(
            'INVALID_ASSET_CODE', format('Asset Code %s is not %s-NNNNNN', code, prefix)
        );
    END IF;
    IF EXISTS (SELECT FROM network.nodes AS n WHERE n.asset_code = code)
        OR EXISTS (SELECT FROM network.pipes AS p WHERE p.asset_code = code) THEN
        PERFORM network.reject(
            'ASSET_CODE_TAKEN', format('Asset Code %s is already taken', code)
        );
    END IF;
END;
$$;

COMMENT ON FUNCTION network.check_loaded_asset_code(text, text) IS
'Rule 12 (Load): raises INVALID_ASSET_CODE unless `code` is NULL or `prefix`-NNNNNN, and
ASSET_CODE_TAKEN if a Node or Pipe already has `code`.';

COMMENT ON FUNCTION network.load_from_staging(text, boolean) IS
'The Load (dummy-data.md § Load): inserts the staging rows into network in dependency order
(Golongan Tarif, Zones, Nodes, Pipes, Customers) through every integrity trigger, in the
calling transaction. One audit_tx (operation load, source = `source`, e.g. file name + SHA-256),
no per-row audit, every feature at version 1. Returns the feature count per table.
Raises: every rule code of the triggers, plus INVALID_ASSET_CODE, ASSET_CODE_TAKEN,
NOMOR_SAMBUNGAN_MISSING and NOMOR_SAMBUNGAN_TAKEN; the MESSAGE names the staging row (table, fid, code).';

-- migrate:down
CREATE OR REPLACE FUNCTION network.check_loaded_asset_code(code text, prefix text) RETURNS void
LANGUAGE plpgsql
IMMUTABLE
SET search_path = pg_catalog
AS $$
BEGIN
    IF code IS NOT NULL AND prefix IS NOT NULL AND code !~ ('^' || prefix || '-[0-9]{6}$') THEN
        PERFORM network.reject(
            'INVALID_ASSET_CODE', format('Asset Code %s is not %s-NNNNNN', code, prefix)
        );
    END IF;
END;
$$;

COMMENT ON FUNCTION network.check_loaded_asset_code(text, text) IS
'Rule 12 (Load): raises INVALID_ASSET_CODE unless `code` is NULL or `prefix`-NNNNNN.';

COMMENT ON FUNCTION network.load_from_staging(text, boolean) IS
'The Load (dummy-data.md § Load): inserts the staging rows into network in dependency order
(Golongan Tarif, Zones, Nodes, Pipes, Customers) through every integrity trigger, in the
calling transaction. One audit_tx (operation load, source = `source`, e.g. file name + SHA-256),
no per-row audit, every feature at version 1. Returns the feature count per table.
Raises: every rule code of the triggers, plus INVALID_ASSET_CODE, NOMOR_SAMBUNGAN_MISSING and
NOMOR_SAMBUNGAN_TAKEN; the MESSAGE names the staging row (table, fid, code).';
