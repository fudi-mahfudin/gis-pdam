-- A small hand-made network in Zone ZN-01 (Karawaci), for tests and demos of later slices.
-- Coordinates are metres east/north of an origin at 106.603 E, 6.188 S (EPSG:32748):
--
--   J4 (0,300) ------------- J3 (100,300) ---- J5 (200,300)  dead end, Customer KRW-01-000001
--      |                        |
--   J1 (0,200) -- V1 (50,200) -- J2 (100,200)                 the loop; V1 a Gate Valve
--      |
--   RSV (0,100)                                               Reservoir
--      |
--   SRC (0,0)                                                 Source, Transmission to RSV
--
-- Features are found by Legacy Code (FIX-...). Idempotent: a second run changes nothing.
DO $$
DECLARE
    origin geometry := st_transform(st_setsrid(st_makepoint(106.603, -6.188), 4326), 32748);
BEGIN
    IF EXISTS (SELECT FROM network.nodes WHERE legacy_code = 'FIX-SRC') THEN
        RETURN;
    END IF;

    INSERT INTO network.nodes (
        legacy_code, node_type, geom, asset_status, name, capacity_lps, capacity_m3,
        reservoir_type, valve_kind, normal_position, operable, diameter_mm
    )
    SELECT
        v.code,
        v.node_type,
        st_translate(origin, v.x, v.y),
        'In Service',
        v.name,
        v.capacity_lps,
        v.capacity_m3,
        v.reservoir_type,
        v.valve_kind,
        v.normal_position,
        v.operable,
        v.diameter_mm
    FROM (
        VALUES
            ('FIX-SRC', 'Source', 0, 0, 'IPA Sitanala', 500, NULL, NULL, NULL, NULL, NULL, NULL),
            ('FIX-RSV', 'Reservoir', 0, 100, NULL, NULL, 5000, 'Ground', NULL, NULL, NULL, NULL),
            ('FIX-J1', 'Junction', 0, 200, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
            ('FIX-V1', 'Valve', 50, 200, NULL, NULL, NULL, NULL, 'Gate', 'Open', true, 150),
            ('FIX-J2', 'Junction', 100, 200, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
            ('FIX-J3', 'Junction', 100, 300, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
            ('FIX-J4', 'Junction', 0, 300, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
            ('FIX-J5', 'Junction', 200, 300, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)
    ) AS v (
        code, node_type, x, y, name, capacity_lps, capacity_m3, reservoir_type, valve_kind,
        normal_position, operable, diameter_mm
    );

    INSERT INTO network.pipes (
        legacy_code, geom, start_node_id, end_node_id, pipe_class, distribution_order,
        material, nominal_diameter_mm, asset_status, installation_year
    )
    SELECT
        'FIX-P-' || v.from_node || '-' || v.to_node,
        st_makeline(a.geom, b.geom),
        a.id,
        b.id,
        v.pipe_class,
        v.distribution_order,
        v.material,
        v.diameter,
        'In Service',
        2005
    FROM (
        VALUES
            ('SRC', 'RSV', 'Transmission', NULL, 'DCIP', 600),
            ('RSV', 'J1', 'Distribution', 'Primary', 'DCIP', 300),
            ('J1', 'V1', 'Distribution', 'Secondary', 'PVC', 150),
            ('V1', 'J2', 'Distribution', 'Secondary', 'PVC', 150),
            ('J2', 'J3', 'Distribution', 'Secondary', 'PVC', 150),
            ('J3', 'J4', 'Distribution', 'Secondary', 'PVC', 150),
            ('J4', 'J1', 'Distribution', 'Secondary', 'PVC', 150),
            ('J3', 'J5', 'Distribution', 'Tertiary', 'PVC', 100)
    ) AS v (from_node, to_node, pipe_class, distribution_order, material, diameter)
    INNER JOIN network.nodes AS a ON a.legacy_code = 'FIX-' || v.from_node
    INNER JOIN network.nodes AS b ON b.legacy_code = 'FIX-' || v.to_node;

    INSERT INTO network.customers (
        legacy_code, nomor_sambungan, geom, name, address, golongan_tarif_id, customer_status,
        meter_size, pipe_id
    )
    SELECT
        'FIX-C1',
        'KRW-01-000001',
        st_translate(origin, 150, 305),
        'Budi Santoso',
        'Jl. Fixture No. 1',
        g.id,
        'Active',
        '½"',
        p.id
    FROM network.pipes AS p
    CROSS JOIN network.golongan_tarif AS g
    WHERE p.legacy_code = 'FIX-P-J3-J5' AND g.code = 'R2';
END;
$$;
