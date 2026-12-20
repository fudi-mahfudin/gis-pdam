"""The areas the generator knows, each pinned to one OSM snapshot."""

from dataclasses import dataclass

SUPPLY_ZONE = "Zona 2"


@dataclass(frozen=True)
class Area:
    name: str
    kecamatan_relation: int
    # IPA Sitanala, the Source: outside every Zone (dummy-data.md § Source, Reservoir, Pumps).
    source_lonlat: tuple[float, float]
    # OSM snapshot the extract is pinned to (Overpass `date:`), also the GeoPackage timestamp.
    snapshot: str
    # SHA-256 of the normalised extract files, `network` and `context` (see fetch.py).
    extract_sha256: str
    context_sha256: str
    # Customers over the whole area (dummy-data.md § Customers: a parameter).
    customers: int
    # The area part of Nomor Sambungan: KRW-ZZ-NNNNNN (dummy-data.md § Codes).
    nomor_prefix: str


KARAWACI = Area(
    name="karawaci",
    kecamatan_relation=11220156,
    source_lonlat=(106.6235, -6.1505),
    snapshot="2026-12-20T00:00:00Z",
    extract_sha256="97d2045a64030def78149c53439756440ef8e09531a8e32edf9d408d422c68ee",
    context_sha256="TODO",
    customers=16_000,
    nomor_prefix="KRW",
)

AREAS = {KARAWACI.name: KARAWACI}
