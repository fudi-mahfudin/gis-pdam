"""The generator's entry point: OSM extract + Area + seed → Staging Contract GeoPackage."""

import random
from pathlib import Path
from typing import Any

from shapely.geometry import Point

from pdam_generator import customer_attrs, customers, findings, gpkg, siting, strays
from pdam_generator.areas import Area
from pdam_generator.customer_layers import customer_layers
from pdam_generator.layers import attribution, layers
from pdam_generator.network import build_network
from pdam_generator.osm import read_extract, to_utm
from pdam_generator.service import split_at_tees
from pdam_generator.status import abandon_and_replace, plan_extensions
from pdam_generator.zoning import ZoneLocator


def generate(doc: dict[str, Any], area: Area, seed: int, out: Path) -> None:
    """Write the synthetic network of `area` to `out`. Same inputs → byte-identical file."""
    rng = random.Random(seed)
    extract = read_extract(doc, area.kecamatan_relation)
    network = build_network(extract, to_utm(*area.source_lonlat), rng)
    plan_extensions(network, rng)
    abandon_and_replace(network, [k.polygon for k in extract.kelurahan], rng)
    services = customers.connect(network, extract, area.customers, rng)
    locator = ZoneLocator(extract.kelurahan)
    ground = siting.Ground(extract)
    findings.seed_tees(network, services, locator, ground, rng)
    split_at_tees(network, services.tees)
    customers.attach_direct(network)
    strays.seed(network, locator, ground, rng)
    customers.size_service_pipes(network)
    zone_of = [locator.zone(Point(c.xy)) for c in network.customers]
    snapshot_year = int(area.snapshot[:4])
    customer_attrs.assign(network, extract, zone_of, snapshot_year, area.nomor_prefix, rng)
    # The city scale has no manifest (dummy-data.md § Distribution).
    extra = customer_layers(network, attribution(area), manifest=area.published)
    gpkg.write(out, [*layers(extract.kelurahan, network, area), *extra], area.snapshot)
