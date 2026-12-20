"""Fetch the pinned OSM extract of an area: `just fetch-osm` (never run in CI).

Raw OSM is ODbL and not committed. Overpass returns the area as it was at the pinned
snapshot (`date:`); the response is normalised (sorted, no server timestamps) so that its
SHA-256 is stable, and the checksum is verified against the one pinned in areas.py.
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
_TYPE_ORDER = {"node": 0, "way": 1, "relation": 2}


def extract_path(area: Area) -> Path:
    return DATA_DIR / f"{area.name}.json"


def query(area: Area) -> str:
    return (
        f'[out:json][timeout:180][date:"{area.snapshot}"][bbox:{BBOX[area.name]}];\n'
        '(rel["boundary"="administrative"]["admin_level"~"^(6|7)$"];\n'
        f' way["highway"~"^({HIGHWAYS})$"];);\n'
        "out body;\n>;\nout skel qt;\n"
    )


def normalise(response: dict[str, Any]) -> bytes:
    """The elements only, sorted by type and id, as compact canonical JSON."""
    elements = sorted(response["elements"], key=lambda e: (_TYPE_ORDER[e["type"]], e["id"]))
    text = json.dumps({"elements": elements}, sort_keys=True, separators=(",", ":"))
    return text.encode() + b"\n"


def _download(area: Area) -> bytes:
    body = urllib.parse.urlencode({"data": query(area)}).encode()
    for mirror in MIRRORS:
        try:
            with urllib.request.urlopen(mirror, data=body, timeout=300) as response:
                return normalise(json.load(response))
        except (OSError, ValueError) as error:
            print(f"{mirror}: {error}", file=sys.stderr)
    raise SystemExit("every Overpass mirror failed")


def main() -> None:
    truststore.inject_into_ssl()  # the OS trust store, as curl uses (corporate proxies)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    area = AREAS[parser.parse_args().area]
    data = _download(area)
    digest = hashlib.sha256(data).hexdigest()
    if digest != area.extract_sha256:
        raise SystemExit(f"checksum mismatch: got {digest}, pinned {area.extract_sha256}")
    extract_path(area).parent.mkdir(parents=True, exist_ok=True)
    extract_path(area).write_bytes(data)
    print(f"{extract_path(area)} ({len(data)} bytes, sha256 {digest})")


if __name__ == "__main__":
    main()
