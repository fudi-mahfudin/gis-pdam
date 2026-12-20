"""Fetch the pinned OSM extract of an area: `just fetch-osm` (never run in CI).

Raw OSM is ODbL and not committed. Overpass returns the area as it was at the pinned
snapshot (`date:`); each response is normalised (sorted, no server timestamps) so that its
SHA-256 is stable, and the checksum is verified against the one pinned in areas.py.

An extract is two files, because one Overpass query for everything runs out of memory on the
public mirrors: `network` (boundaries and the road classes we pipe, S3) and `context`
(buildings, service roads and the landuse where no Customer lives, S4).
"""

import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import truststore

from pdam_generator.areas import AREAS, Area

DATA_DIR = Path(__file__).parent.parent / "data" / "osm"
# maps.mail.ru worked on 2026-12-20; the others are fallbacks (Overpass mirrors are flaky).
MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
BBOX = {"karawaci": "-6.225,106.565,-6.150,106.650"}
HIGHWAYS = "trunk|primary|secondary|tertiary|residential|living_street"
EXCLUDED_LANDUSE = "industrial|cemetery|reservoir|basin"
SELECTIONS = {
    "network": (
        '(rel["boundary"="administrative"]["admin_level"~"^(6|7)$"];\n'
        f' way["highway"~"^({HIGHWAYS})$"];);\n'
    ),
    "context": (
        '(way["building"]; rel["building"]; way["highway"="service"];\n'
        f' way["landuse"~"^({EXCLUDED_LANDUSE})$"]; rel["landuse"~"^({EXCLUDED_LANDUSE})$"];\n'
        ' way["natural"="water"]; rel["natural"="water"];);\n'
    ),
}
_TYPE_ORDER = {"node": 0, "way": 1, "relation": 2}


def extract_paths(area: Area) -> tuple[Path, Path]:
    """The `network` and `context` files of the area's extract."""
    return DATA_DIR / f"{area.name}.json", DATA_DIR / f"{area.name}-context.json"


def _pins(area: Area) -> tuple[str, str]:
    return area.extract_sha256, area.context_sha256


def query(area: Area, part: str) -> str:
    return (
        f'[out:json][timeout:180][date:"{area.snapshot}"][bbox:{BBOX[area.name]}];\n'
        f"{SELECTIONS[part]}out body;\n>;\nout skel qt;\n"
    )


def normalise(response: dict[str, Any]) -> bytes:
    """The elements only, sorted by type and id, as compact canonical JSON."""
    elements = sorted(response["elements"], key=lambda e: (_TYPE_ORDER[e["type"]], e["id"]))
    text = json.dumps({"elements": elements}, sort_keys=True, separators=(",", ":"))
    return text.encode() + b"\n"


def read_pinned(area: Area) -> dict[str, Any]:
    """Both files of the extract, checksums verified, as one document (elements deduplicated:
    a node can belong to a road and a building)."""
    elements: dict[tuple[str, int], Any] = {}
    for path, pinned in zip(extract_paths(area), _pins(area), strict=True):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != pinned:
            raise ValueError(f"{path} does not match the pinned snapshot checksum")
        for e in json.loads(data)["elements"]:
            elements[(e["type"], e["id"])] = e
    return {
        "elements": [elements[k] for k in sorted(elements, key=lambda k: (_TYPE_ORDER[k[0]], k[1]))]
    }


def _download(area: Area, part: str) -> bytes:
    body = urllib.parse.urlencode({"data": query(area, part)}).encode()
    for mirror in MIRRORS:
        try:
            with urllib.request.urlopen(mirror, data=body, timeout=300) as response:
                return normalise(json.load(response))
        except (OSError, ValueError, KeyError) as error:
            print(f"{mirror}: {error}", file=sys.stderr)
    raise SystemExit("every Overpass mirror failed")


def main() -> None:
    truststore.inject_into_ssl()  # the OS trust store, as curl uses (corporate proxies)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    area = AREAS[parser.parse_args().area]
    for part, path, pinned in zip(SELECTIONS, extract_paths(area), _pins(area), strict=True):
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == pinned:
            print(f"{path} already matches the pinned checksum")
            continue
        data = _download(area, part)
        digest = hashlib.sha256(data).hexdigest()
        if digest != pinned:
            raise SystemExit(f"{part}: checksum mismatch: got {digest}, pinned {pinned}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"{path} ({len(data)} bytes, sha256 {digest})")


if __name__ == "__main__":
    main()
