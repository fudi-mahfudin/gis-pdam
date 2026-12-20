"""The Staging Contract layers (db/STAGING_CONTRACT.md): names and columns are the contract."""

from collections import Counter

from shapely.geometry import LineString, MultiPolygon, Point

from pdam_generator.areas import SUPPLY_ZONE, Area
from pdam_generator.gpkg import Layer
from pdam_generator.model import Network
from pdam_generator.osm import Kelurahan

# Tirta Benteng, Perwal 70/2022 (schema.md § Golongan Tarif): code, name, Kelompok.
GOLONGAN_TARIF = [
    ("S1", "Sosial Umum", "I"),
    ("S2", "Sosial Khusus", "I"),
    ("R1", "Rumah Tangga 1", "I"),
    ("R2", "Rumah Tangga 2", "II"),
    ("R3", "Rumah Tangga 3", "II"),
    ("R4", "Rumah Tangga 4", "II"),
    ("R5", "Rumah Tangga 5", "II"),
    ("IP", "Instansi Pemerintah", "III"),
    ("N1", "Niaga 1", "III"),
    ("N2", "Niaga 2", "III"),
    ("N3", "Niaga 3", "III"),
    ("N4", "Niaga 4", "III"),
    ("IND", "Industri", "III"),
    ("BSH", "Pelabuhan Udara / Pelabuhan Laut", "III"),
    ("K", "Kesepakatan", "Khusus"),
]


def attribution(area: Area) -> str:
    return (
        f"Synthetic PDAM network derived from OpenStreetMap ({area.name}, snapshot "
        f"{area.snapshot}). Map data © OpenStreetMap contributors, available under the Open "
        "Database License (ODbL) 1.0: https://www.openstreetmap.org/copyright"
    )


def zone_code(index: int) -> str:
    return f"ZN-{index + 1:02d}"


def layers(kelurahan: list[Kelurahan], network: Network, area: Area) -> list[Layer]:
    text = attribution(area)
    golongan = Layer(
        "golongan_tarif",
        None,
        [("code", "TEXT"), ("name", "TEXT"), ("kelompok", "TEXT")],
        GOLONGAN_TARIF,
        "Golongan Tarif lookup (Perwal Kota Tangerang 70/2022)",
    )
    zones = Layer(
        "zones",
        "MULTIPOLYGON",
        [("code", "TEXT"), ("name", "TEXT"), ("supply_zone", "TEXT")],
        [
            (zone_code(i), k.name, SUPPLY_ZONE, MultiPolygon(k.polygon))
            for i, k in enumerate(kelurahan)
        ],
        text,
    )
    return [golongan, zones, *network_layers(network, text)]


PREFIX = {
    "Junction": "JCT",
    "Valve": "VLV",
    "Hydrant": "HYD",
    "Bulk Meter": "BMT",
    "Pump": "PMP",
    "Reservoir": "RSV",
    "Source": "SRC",
}
NODE_ATTRIBUTES = [
    ("valve_kind", "TEXT"),
    ("normal_position", "TEXT"),
    ("operable", "BOOLEAN"),
    ("diameter_mm", "INTEGER"),
    ("serial", "TEXT"),
    ("metered_zone", "TEXT"),
    ("capacity_lps", "REAL"),
    ("head_m", "REAL"),
    ("capacity_m3", "REAL"),
    ("reservoir_type", "TEXT"),
    ("name", "TEXT"),
]
COMMON = [
    ("asset_status", "TEXT"),
    ("installation_year", "INTEGER"),
    ("legacy_code", "TEXT"),
    ("notes", "TEXT"),
]


def asset_codes(network: Network) -> list[str]:
    """Sequential per type in creation order: JCT-000001, VLV-000001, … (rule 12)."""
    seen: Counter[str] = Counter()
    codes = []
    for node in network.nodes:
        seen[node.node_type] += 1
        codes.append(f"{PREFIX[node.node_type]}-{seen[node.node_type]:06d}")
    return codes


def network_layers(network: Network, description: str) -> list[Layer]:
    codes = asset_codes(network)
    node_rows = [
        (
            codes[i],
            n.node_type,
            n.asset_status,
            n.installation_year,
            None,
            None,
            *(n.attrs.get(name) for name, _ in NODE_ATTRIBUTES),
            Point(n.xy),
        )
        for i, n in enumerate(network.nodes)
    ]
    nodes = Layer(
        "nodes",
        "POINT",
        [("asset_code", "TEXT"), ("node_type", "TEXT"), *COMMON, *NODE_ATTRIBUTES],
        node_rows,
        description,
    )
    pipe_rows = [
        (
            f"PIP-{i + 1:06d}",
            codes[p.start],
            codes[p.end],
            p.spec.pipe_class,
            p.spec.distribution_order,
            p.spec.material,
            p.spec.nominal_diameter_mm,
            p.spec.asset_status,
            p.spec.installation_year,
            None,
            None,
            LineString(p.coords),
        )
        for i, p in enumerate(network.pipes)
    ]
    pipe_columns = [
        ("asset_code", "TEXT"),
        ("start_node", "TEXT"),
        ("end_node", "TEXT"),
        ("pipe_class", "TEXT"),
        ("distribution_order", "TEXT"),
        ("material", "TEXT"),
        ("nominal_diameter_mm", "INTEGER"),
        *COMMON,
    ]
    return [nodes, Layer("pipes", "LINESTRING", pipe_columns, pipe_rows, description)]
