# Pinned stack (S1): PostgreSQL 18.6, PostGIS 3.6.4 (base image digest), pgRouting 4.0.3 (PGDG).
# postgis/postgis publishes amd64 only; on arm64 hosts Docker runs it under emulation.
FROM postgis/postgis:18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4

ARG PGROUTING_VERSION=4.0.3-1.pgdg13+1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        "postgresql-${PG_MAJOR}-pgrouting=${PGROUTING_VERSION}" \
    && rm -rf /var/lib/apt/lists/*

# Extensions are created by the dbmate migrations in db/, not by the base image's init script
# (which would also install postgis_topology and the tiger geocoder, which we do not use).
RUN rm /docker-entrypoint-initdb.d/10_postgis.sh

# pg_hba is generated at every start from the container's networks and DB_LAN_CIDR.
COPY --chmod=755 pdam-entrypoint.sh /usr/local/bin/pdam-entrypoint.sh
ENTRYPOINT ["pdam-entrypoint.sh"]
CMD ["postgres"]
