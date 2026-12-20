"""The `customers` layer and the `manifest` table (db/STAGING_CONTRACT.md)."""

from shapely.geometry import Point

from pdam_generator.gpkg import Layer
from pdam_generator.layers import asset_codes
from pdam_generator.model import Network

CUSTOMER_COLUMNS = [
    ("nomor_sambungan", "TEXT"),
    ("name", "TEXT"),
    ("address", "TEXT"),
    ("golongan_tarif", "TEXT"),
    ("customer_status", "TEXT"),
    ("connection_date", "DATE"),
    ("meter_serial", "TEXT"),
    ("meter_size", "TEXT"),
    ("meter_brand", "TEXT"),
    ("meter_installation_year", "INTEGER"),
]
MANIFEST_COLUMNS = [
    ("check_code", "TEXT"),
    ("layer", "TEXT"),
    ("feature", "TEXT"),
    ("note", "TEXT"),
]


def pipe_code(index: int) -> str:
    return f"PIP-{index + 1:06d}"


def customer_layers(network: Network, description: str, manifest: bool = True) -> list[Layer]:
    """The `customers` layer, and the `manifest` table unless `manifest` is False."""
    rows = [
        (
            *(c.attrs.get(name) for name, _ in CUSTOMER_COLUMNS),
            pipe_code(c.pipe),
            None,
            None,
            Point(c.xy),
        )
        for c in network.customers
    ]
    columns = [*CUSTOMER_COLUMNS, ("pipe", "TEXT"), ("legacy_code", "TEXT"), ("notes", "TEXT")]
    customers = Layer("customers", "POINT", columns, rows, description)
    codes = {
        "nodes": asset_codes(network),
        "pipes": [pipe_code(i) for i in range(len(network.pipes))],
        "customers": [str(c.attrs["nomor_sambungan"]) for c in network.customers],
    }
    manifest_rows = [
        (f.check_code, f.layer, codes[f.layer][f.index], f.note) for f in network.findings
    ]
    manifest_table = Layer(
        "manifest",
        None,
        MANIFEST_COLUMNS,
        manifest_rows,
        "Deliberate Validation Report findings seeded by the generator (dummy-data.md)",
    )
    return [customers, manifest_table] if manifest else [customers]
