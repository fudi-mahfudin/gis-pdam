-- migrate:up
-- S2: rule-code rejections, coded-value domains (rule 9), Golongan Tarif and Asset Codes (rule 12).

-- Every rejection raises its rule code in DETAIL (docs/spec/schema.md § Rule codes).
-- VOLATILE, so the planner never folds a call and raises on a branch that is not taken.
CREATE FUNCTION network.reject(rule text, message text) RETURNS void
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    RAISE EXCEPTION USING MESSAGE = message, DETAIL = rule;
END;
$$;

COMMENT ON FUNCTION network.reject(text, text) IS
'Raises the rejection `rule` (a code from docs/spec/schema.md § Rule codes) with SQLSTATE P0001,
MESSAGE = message and DETAIL = rule. Never returns.';

-- One row per allowed value of each coded-value domain. Values are the spec's own words.
CREATE TABLE network.coded_values (
    domain text NOT NULL,
    value text NOT NULL,
    sort_order integer NOT NULL,
    PRIMARY KEY (domain, value)
);

COMMENT ON TABLE network.coded_values IS
'Coded-value domains (rule 9). Read-only for every role; changed only by migration.';

INSERT INTO network.coded_values (domain, value, sort_order)
SELECT
    d.domain,
    v.value,
    v.ord::integer AS sort_order
FROM (
    VALUES
        ('asset_status', ARRAY['Planned', 'In Service', 'Abandoned']),
        (
            'node_type',
            ARRAY['Junction', 'Valve', 'Hydrant', 'Bulk Meter', 'Pump', 'Reservoir', 'Source']
        ),
        ('valve_kind', ARRAY['Gate', 'Butterfly', 'PRV', 'Check', 'Air Release', 'Washout']),
        ('normal_position', ARRAY['Open', 'Closed']),
        ('reservoir_type', ARRAY['Ground', 'Elevated']),
        ('pipe_class', ARRAY['Transmission', 'Distribution', 'Service']),
        ('distribution_order', ARRAY['Primary', 'Secondary', 'Tertiary', 'Pelayanan']),
        ('material', ARRAY['PVC', 'HDPE', 'DCIP', 'Steel', 'GIP', 'ACP', 'Unknown']),
        -- Nominal Diameter in mm: the standard PVC/HDPE/DCIP sizes from 15 to 800.
        (
            'nominal_diameter_mm',
            ARRAY[
                '15', '20', '25', '32', '40', '50', '63', '75', '90', '100', '110', '150', '160',
                '200', '225', '250', '300', '315', '350', '400', '450', '500', '600', '700', '800'
            ]
        ),
        ('customer_status', ARRAY['Active', 'Temporarily Closed', 'Disconnected']),
        ('meter_size', ARRAY['½"', '¾"', '1"', '1½"', '2"']),
        ('kelompok', ARRAY['I', 'II', 'III', 'Khusus'])
) AS d (domain, vals)
CROSS JOIN LATERAL unnest(d.vals) WITH ORDINALITY AS v (value, ord);

CREATE FUNCTION network.check_coded(domain text, value text, required boolean) RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
BEGIN
    IF value IS NULL THEN
        IF required THEN
            PERFORM network.reject('INVALID_VALUE', format('%s is required', domain));
        END IF;
        RETURN;
    END IF;
    IF NOT EXISTS (
        SELECT FROM network.coded_values AS cv WHERE cv.domain = $1 AND cv.value = $2
    ) THEN
        PERFORM network.reject(
            'INVALID_VALUE', format('%L is not a valid %s', value, domain)
        );
    END IF;
END;
$$;

COMMENT ON FUNCTION network.check_coded(text, text, boolean) IS
'Rule 9: raises INVALID_VALUE unless `value` is in coded domain `domain`
(NULL passes unless `required`).';

-- Golongan Tarif (lookup): seeded with the Tirta Benteng codes (Perwal Kota Tangerang 70/2022).
CREATE TABLE network.golongan_tarif (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version integer NOT NULL DEFAULT 1,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    kelompok text NOT NULL
);

COMMENT ON TABLE network.golongan_tarif IS
'Golongan Tarif: tariff code, name and Kelompok (I / II / III / Khusus). No prices.';

CREATE FUNCTION network.golongan_tarif_check() RETURNS trigger
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
BEGIN
    PERFORM network.check_coded('kelompok', NEW.kelompok, true);
    RETURN NEW;
END;
$$;

CREATE TRIGGER golongan_tarif_check
BEFORE INSERT OR UPDATE ON network.golongan_tarif
FOR EACH ROW EXECUTE FUNCTION network.golongan_tarif_check();

INSERT INTO network.golongan_tarif (code, name, kelompok) VALUES
    ('S1', 'Sosial Umum', 'I'),
    ('S2', 'Sosial Khusus', 'I'),
    ('R1', 'Rumah Tangga 1', 'I'),
    ('R2', 'Rumah Tangga 2', 'II'),
    ('R3', 'Rumah Tangga 3', 'II'),
    ('R4', 'Rumah Tangga 4', 'II'),
    ('R5', 'Rumah Tangga 5', 'II'),
    ('IP', 'Instansi Pemerintah', 'III'),
    ('N1', 'Niaga 1', 'III'),
    ('N2', 'Niaga 2', 'III'),
    ('N3', 'Niaga 3', 'III'),
    ('N4', 'Niaga 4', 'III'),
    ('IND', 'Industri', 'III'),
    ('BSH', 'Pelabuhan Udara / Pelabuhan Laut', 'III'),
    ('K', 'Kesepakatan', 'Khusus');

-- Rule 12: one sequence per Asset Code type.
CREATE SEQUENCE network.asset_code_jct_seq;
CREATE SEQUENCE network.asset_code_vlv_seq;
CREATE SEQUENCE network.asset_code_hyd_seq;
CREATE SEQUENCE network.asset_code_bmt_seq;
CREATE SEQUENCE network.asset_code_pmp_seq;
CREATE SEQUENCE network.asset_code_rsv_seq;
CREATE SEQUENCE network.asset_code_src_seq;
CREATE SEQUENCE network.asset_code_pip_seq;

CREATE FUNCTION network.asset_code_prefix(node_type text) RETURNS text
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT CASE node_type
        WHEN 'Junction' THEN 'JCT'
        WHEN 'Valve' THEN 'VLV'
        WHEN 'Hydrant' THEN 'HYD'
        WHEN 'Bulk Meter' THEN 'BMT'
        WHEN 'Pump' THEN 'PMP'
        WHEN 'Reservoir' THEN 'RSV'
        WHEN 'Source' THEN 'SRC'
    END;
$$;

COMMENT ON FUNCTION network.asset_code_prefix(text) IS
'The Asset Code prefix (without the dash) of a node type; NULL for an unknown type.';

CREATE FUNCTION network.next_asset_code(prefix text) RETURNS text
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog
AS $$
    SELECT prefix || '-' || lpad(
        nextval(format('network.asset_code_%s_seq', lower(prefix))::regclass)::text, 6, '0'
    );
$$;

COMMENT ON FUNCTION network.next_asset_code(text) IS
'Rule 12: the next Asset Code for `prefix` (JCT, VLV, HYD, BMT, PMP, RSV, SRC or PIP),
e.g. PIP-000001, from that prefix''s own sequence.';

-- migrate:down
DROP FUNCTION network.next_asset_code(text);
DROP FUNCTION network.asset_code_prefix(text);
DROP SEQUENCE network.asset_code_jct_seq, network.asset_code_vlv_seq, network.asset_code_hyd_seq,
network.asset_code_bmt_seq, network.asset_code_pmp_seq, network.asset_code_rsv_seq,
network.asset_code_src_seq, network.asset_code_pip_seq;
DROP TABLE network.golongan_tarif;
DROP FUNCTION network.golongan_tarif_check();
DROP FUNCTION network.check_coded(text, text, boolean);
DROP TABLE network.coded_values;
DROP FUNCTION network.reject(text, text);
