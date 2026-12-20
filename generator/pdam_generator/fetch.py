"""Fetch the pinned OSM extract of an area: `just fetch-osm`.

Raw OSM is ODbL and not committed. The normalised extract is published once as a GitHub
Release asset, which is tried first (CI uses only this and never calls Overpass). Overpass
is the fallback, and the way the extract was made: it returns the area as it was at the pinned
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
RELEASE_ASSET = {
    "karawaci": "https://github.com/fudi-mahfudin/gis-pdam/releases/download/"
    "osm-karawaci-20261220/osm-karawaci-20261220.json",
}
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


def _from_release(area: Area) -> bytes | None:
    url = RELEASE_ASSET.get(area.name)
    if url is None:
        return None
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            data: bytes = response.read()
    except OSError as error:
        print(f"{url}: {error}", file=sys.stderr)
        return None
    if hashlib.sha256(data).hexdigest() != area.extract_sha256:
        print(f"{url}: checksum mismatch, falling back to Overpass", file=sys.stderr)
        return None
    return data


def _from_overpass(area: Area) -> bytes:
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
    parser.add_argument("--release-only", action="store_true", help="never call Overpass (CI)")
    args = parser.parse_args()
    area = AREAS[args.area]
    data = _from_release(area)
    if data is None:
        if args.release_only:
            raise SystemExit("the release asset could not be fetched and --release-only is set")
        data = _from_overpass(area)
    digest = hashlib.sha256(data).hexdigest()
    if digest != area.extract_sha256:
        raise SystemExit(f"checksum mismatch: got {digest}, pinned {area.extract_sha256}")
    extract_path(area).parent.mkdir(parents=True, exist_ok=True)
    extract_path(area).write_bytes(data)
    print(f"{extract_path(area)} ({len(data)} bytes, sha256 {digest})")


if __name__ == "__main__":
    main()
