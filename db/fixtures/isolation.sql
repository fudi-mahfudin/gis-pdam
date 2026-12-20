-- A hand-made network for Valve Isolation and trace tests (schema.md § Analysis semantics).
-- Coordinates are metres east/north of an origin at 106.620 E, 6.180 S (EPSG:32748).
-- Every Valve is an Open, operable Gate unless noted.
--
--                                     J8 (300,250)  dead end; Planned Pipe J8-J1 and
--                                      |             Abandoned Pipe J8-J3 (they carry nothing)
--                                     V7 (300,200)  inoperable
--                                      |
--                                     J7 (300,150)
--                                      |
--                                     V6 (300,100)
--                                      |
--                                     J6 (300,50)
--                                      |
--  SRC --- RSV --- V0 --- J1 -- V1 -- J2 -- V2 -- J3 (400,0)
--  (0,0)  (100,0) (150,0) (200,0)(250,0)(300,0)(350,0) |
--                          |                          V3 (400,-50)
--                         V5 (200,-50)                 |
--                          |                          J4 (400,-100)
--                         J5 (200,-100) ---- V4 (300,-100) --- J4
--                          |
--                         V8 (200,-150)  Normal Position Closed (a Zone boundary)
--                          |
--                         J9 (200,-200)  dead end, only fed through V8
--
-- Pipes are named ISO-P-<from>-<to>; SRC-RSV is Transmission. Customers: three on V1-J2
-- (Active, Temporarily Closed, Disconnected), one Active on V7-J8 and one Active on V8-J9.
-- Features are found by Legacy Code (ISO-...). Idempotent: a second run changes nothing.
DO $$
DECLARE
    origin geometry := st_transform(st_setsrid(st_makepoint(106.620, -6.180), 4326), 32748);
BEGIN
    IF EXISTS (SELECT FROM network.nodes WHERE legacy_code = 'ISO-SRC') THEN
        RETURN;
    END IF;

    INSERT INTO network.nodes (
        legacy_code, node_type, geom, asset_status, name, capacity_m3, reservoir_type,
        valve_kind, normal_position, operable
    )
    SELECT
        'ISO-' || v.code,
        v.node_type,
        st_translate(origin, v.x, v.y),
        'In Service',
        CASE WHEN v.node_type = 'Source' THEN 'IPA Fixture' END,
        CASE WHEN v.node_type = 'Reservoir' THEN 2000 END,
        CASE WHEN v.node_type = 'Reservoir' THEN 'Ground' END,
        CASE WHEN v.node_type = 'Valve' THEN 'Gate' END,
        CASE WHEN v.node_type = 'Valve' THEN v.normal_position END,
        CASE WHEN v.node_type = 'Valve' THEN v.operable END
    FROM (
        VALUES
            ('SRC', 'Source', 0, 0, NULL, NULL),
            ('RSV', 'Reservoir', 100, 0, NULL, NULL),
            ('V0', 'Valve', 150, 0, 'Open', true),
            ('J1', 'Junction', 200, 0, NULL, NULL),
            ('V1', 'Valve', 250, 0, 'Open', true),
            ('J2', 'Junction', 300, 0, NULL, NULL),
            ('V2', 'Valve', 350, 0, 'Open', true),
            ('J3', 'Junction', 400, 0, NULL, NULL),
            ('V3', 'Valve', 400, -50, 'Open', true),
            ('J4', 'Junction', 400, -100, NULL, NULL),
            ('V4', 'Valve', 300, -100, 'Open', true),
            ('J5', 'Junction', 200, -100, NULL, NULL),
            ('V5', 'Valve', 200, -50, 'Open', true),
            ('J6', 'Junction', 300, 50, NULL, NULL),
            ('V6', 'Valve', 300, 100, 'Open', true),
            ('J7', 'Junction', 300, 150, NULL, NULL),
            ('V7', 'Valve', 300, 200, 'Open', false),
            ('J8', 'Junction', 300, 250, NULL, NULL),
            ('V8', 'Valve', 200, -150, 'Closed', true),
            ('J9', 'Junction', 200, -200, NULL, NULL)
    ) AS v (code, node_type, x, y, normal_position, operable);

    INSERT INTO network.pipes (
        legacy_code, geom, start_node_id, end_node_id, pipe_class, distribution_order,
        material, nominal_diameter_mm, asset_status
    )
    SELECT
        'ISO-P-' || v.from_node || '-' || v.to_node,
        st_makeline(a.geom, b.geom),
        a.id,
        b.id,
        CASE WHEN v.from_node = 'SRC' THEN 'Transmission' ELSE 'Distribution' END,
        CASE WHEN v.from_node <> 'SRC' THEN 'Tertiary' END,
        'PVC',
        CASE WHEN v.from_node = 'SRC' THEN 400 ELSE 100 END,
        v.asset_status
    FROM (
        VALUES
            ('SRC', 'RSV', 'In Service'),
            ('RSV', 'V0', 'In Service'),
            ('V0', 'J1', 'In Service'),
            ('J1', 'V1', 'In Service'),
            ('V1', 'J2', 'In Service'),
            ('J2', 'V2', 'In Service'),
            ('V2', 'J3', 'In Service'),
            ('J3', 'V3', 'In Service'),
            ('V3', 'J4', 'In Service'),
            ('J4', 'V4', 'In Service'),
            ('V4', 'J5', 'In Service'),
            ('J5', 'V5', 'In Service'),
            ('V5', 'J1', 'In Service'),
            ('J2', 'J6', 'In Service'),
            ('J6', 'V6', 'In Service'),
            ('V6', 'J7', 'In Service'),
            ('J7', 'V7', 'In Service'),
            ('V7', 'J8', 'In Service'),
            ('J8', 'J1', 'Planned'),
            ('J8', 'J3', 'Abandoned'),
            ('J5', 'V8', 'In Service'),
            ('V8', 'J9', 'In Service')
    ) AS v (from_node, to_node, asset_status)
    INNER JOIN network.nodes AS a ON a.legacy_code = 'ISO-' || v.from_node
    INNER JOIN network.nodes AS b ON b.legacy_code = 'ISO-' || v.to_node;

    INSERT INTO network.customers (
        legacy_code, nomor_sambungan, geom, name, address, customer_status, pipe_id
    )
    SELECT
        'ISO-' || v.code,
        'ISO-' || v.code,
        st_translate(origin, v.x, v.y),
        'Pelanggan ' || v.code,
        'Jl. Isolasi ' || v.code,
        v.customer_status,
        p.id
    FROM (
        VALUES
            ('C1', 'V1-J2', 'Active', 270, 5),
            ('C2', 'V1-J2', 'Temporarily Closed', 280, 5),
            ('C3', 'V1-J2', 'Disconnected', 290, 5),
            ('C4', 'V7-J8', 'Active', 305, 230),
            ('C5', 'V8-J9', 'Active', 205, -180)
    ) AS v (code, pipe, customer_status, x, y)
    INNER JOIN network.pipes AS p ON p.legacy_code = 'ISO-P-' || v.pipe;
END;
$$;
