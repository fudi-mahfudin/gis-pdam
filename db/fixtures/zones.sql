-- Two hand-made, adjoining Zones in Karawaci (Kota Tangerang), for tests and the S1 demo.
-- Idempotent, so the demo seed can run it more than once: an existing Zone is skipped before
-- the insert, because the overlap trigger would reject it before ON CONFLICT is reached.
INSERT INTO network.zones (code, name, supply_zone, geom)
SELECT
    v.code,
    v.name,
    'Zona 2' AS supply_zone,
    st_multi(st_transform(st_makeenvelope(v.xmin, -6.190, v.xmax, -6.175, 4326), 32748)) AS geom
FROM (
    VALUES
        ('ZN-01', 'Karawaci', 106.600, 106.615),
        ('ZN-02', 'Cimone', 106.615, 106.630)
) AS v (code, name, xmin, xmax)
WHERE
    NOT EXISTS (
        SELECT FROM network.zones AS z
        WHERE z.code = v.code
    )
ON CONFLICT (code) DO NOTHING;
