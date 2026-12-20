-- A tiny Load file as ogr2ogr writes it into `staging` (db/STAGING_CONTRACT.md): one Zone and
-- a Junction - Junction Pipe in EPSG:32748, for the History tests of a loaded feature.
TRUNCATE staging.golongan_tarif, staging.zones, staging.nodes, staging.pipes, staging.customers;

INSERT INTO staging.zones (code, name, supply_zone, geom)
VALUES (
    'ZN-01', 'Karawaci', 'Zona 2',
    'SRID=32748;MULTIPOLYGON(((675900 9315900, 676300 9315900, 676300 9316100,
    675900 9316100, 675900 9315900)))'
);

INSERT INTO staging.nodes (asset_code, node_type, asset_status, geom)
VALUES
('JCT-000001', 'Junction', 'In Service', 'SRID=32748;POINT(676000 9316000)'),
('JCT-000002', 'Junction', 'In Service', 'SRID=32748;POINT(676100 9316000)');

INSERT INTO staging.pipes (
    asset_code, start_node, end_node, pipe_class, distribution_order, material,
    nominal_diameter_mm, asset_status, geom
)
VALUES (
    'PIP-000001', 'JCT-000001', 'JCT-000002', 'Distribution', 'Tertiary', 'PVC', 100,
    'In Service', 'SRID=32748;LINESTRING(676000 9316000, 676100 9316000)'
);
