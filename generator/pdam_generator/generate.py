"""The generator's entry point: OSM extract + Area + seed → Staging Contract GeoPackage."""

import random
from pathlib import Path
from typing import Any

from pdam_generator import gpkg
from pdam_generator.areas import Area
from pdam_generator.layers import layers
from pdam_generator.network import build_network
from pdam_generator.osm import read_extract, to_utm
from pdam_generator.status import abandon_and_replace, plan_extensions


def generate(doc: dict[str, Any], area: Area, seed: int, out: Path) -> None:
    """Write the synthetic network of `area` to `out`. Same inputs → byte-identical file."""
    rng = random.Random(seed)
    extract = read_extract(doc, area.kecamatan_relation)
    network = build_network(extract, to_utm(*area.source_lonlat), rng)
    plan_extensions(network, rng)
    abandon_and_replace(network, [k.polygon for k in extract.kelurahan], rng)
    gpkg.write(out, layers(extract.kelurahan, network, area), area.snapshot)
