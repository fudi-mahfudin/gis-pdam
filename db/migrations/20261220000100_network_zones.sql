-- migrate:up
-- S1: extensions, schema network, the Zone table and its tile function.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgrouting;

CREATE SCHEMA network;

-- Common columns: `version` starts at 1 and is bumped on every UPDATE, whichever client
-- made the change (docs/spec/schema.md § Common columns).
CREATE FUNCTION network.bump_version() RETURNS trigger
LANGUAGE plpgsql
VOLATILE
SET search_path = pg_catalog
AS $$
BEGIN
    NEW.version := OLD.version + 1;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION network.bump_version() IS
'BEFORE UPDATE row trigger for every network feature table: sets version to the old version + 1.';

CREATE TABLE network.zones (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version integer NOT NULL DEFAULT 1,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    supply_zone text,
    geom public.GEOMETRY (MULTIPOLYGON, 32748) NOT NULL
);

COMMENT ON TABLE network.zones IS
'Zone: one sel dasar/DMA polygon (GLOSSARY.md). Supply Zone is a text label.';

CREATE TRIGGER zones_bump_version
BEFORE UPDATE ON network.zones
FOR EACH ROW EXECUTE FUNCTION network.bump_version();

-- Tiles are cut in EPSG:3857, so index the 3857 geometry the tile function filters on.
CREATE INDEX zones_geom_3857_idx ON network.zones
USING gist (public.st_transform(geom, 3857));

CREATE FUNCTION network.tile_zones(z integer, x integer, y integer) RETURNS bytea
LANGUAGE sql
STABLE
PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
    WITH bounds AS (
        SELECT st_tileenvelope(z, x, y) AS geom
    ),

    features AS (
        SELECT
            zn.id,
            zn.version,
            zn.code,
            zn.name,
            zn.supply_zone,
            st_asmvtgeom(st_transform(zn.geom, 3857), bounds.geom) AS geom
        FROM network.zones AS zn
        CROSS JOIN bounds
        WHERE st_transform(zn.geom, 3857) && bounds.geom
    )

    SELECT coalesce(st_asmvt(features, 'zones', 4096, 'geom', 'id'), '')
    FROM features;
$$;

COMMENT ON FUNCTION network.tile_zones(integer, integer, integer) IS
'Martin-compatible MVT of layer "zones" for tile z/x/y (EPSG:3857). Every zoom.
Feature id = zones.id; properties: version, code, name, supply_zone.
Returns an empty bytea where no Zone intersects the tile. Raises no rule codes.';

-- migrate:down
DROP SCHEMA network CASCADE;
