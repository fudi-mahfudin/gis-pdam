"""Fetch the pinned OSM extract of an area: `just fetch-osm`.

Raw OSM is ODbL and not committed. The normalised extract is published once as GitHub
Release assets, which are tried first (CI uses only these and never calls Overpass).
Overpass is the fallback, and the way the extract was made: it returns the area as it was at
the pinned snapshot (`date:`); the response is normalised (sorted, no server timestamps) so
that its SHA-256 is stable, and the checksum is verified against the one pinned in areas.py.

An extract is two files: `network` (boundaries and the road classes we pipe, S3) and
`context` (buildings, service roads and the landuse where no Customer lives, S4). The public
mirrors run out of memory on one query for everything, so `context` is fetched as several
queries whose elements are merged before normalising.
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
_RELEASE = "https://github.com/fudi-mahfudin/gis-pdam/releases/download/osm-karawaci-20261220/"
RELEASE_ASSETS = {
    "karawaci": (
        _RELEASE + "osm-karawaci-20261220.json",
        _RELEASE + "osm-karawaci-context-20261220.json",
    ),
}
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
    "network": [
        '(rel["boundary"="administrative"]["admin_level"~"^(6|7)$"];\n'
        f' way["highway"~"^({HIGHWAYS})$"];);\n'
    ],
    "context": [
        'way["building"];\n',
        '(rel["building"]; way["highway"="service"];\n'
        f' way["landuse"~"^({EXCLUDED_LANDUSE})$"]; rel["landuse"~"^({EXCLUDED_LANDUSE})$"];\n'
        ' way["natural"="water"]; rel["natural"="water"];);\n',
    ],
}
_TYPE_ORDER = {"node": 0, "way": 1, "relation": 2}


def extract_paths(area: Area) -> tuple[Path, Path]:
    """The `network` and `context` files of the area's extract."""
    return DATA_DIR / f"{area.name}.json", DATA_DIR / f"{area.name}-context.json"


def _pins(area: Area) -> tuple[str, str]:
    return area.extract_sha256, area.context_sha256


def query(area: Area, selection: str) -> str:
    return (
        f'[out:json][timeout:180][date:"{area.snapshot}"][bbox:{BBOX[area.name]}];\n'
        f"{selection}out body;\n>;\nout skel qt;\n"
    )


def _sorted(elements: dict[tuple[str, int], Any]) -> list[Any]:
    return [elements[k] for k in sorted(elements, key=lambda k: (_TYPE_ORDER[k[0]], k[1]))]


def normalise(responses: list[dict[str, Any]]) -> bytes:
    """The elements only (deduplicated, sorted by type and id), as compact canonical JSON."""
    elements = {(e["type"], e["id"]): e for r in responses for e in r["elements"]}
    text = json.dumps({"elements": _sorted(elements)}, sort_keys=True, separators=(",", ":"))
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
    return {"elements": _sorted(elements)}


def _from_release(url: str, pinned: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            data: bytes = response.read()
    except OSError as error:
        print(f"{url}: {error}", file=sys.stderr)
        return None
    if hashlib.sha256(data).hexdigest() != pinned:
        print(f"{url}: checksum mismatch, falling back to Overpass", file=sys.stderr)
        return None
    return data


def _overpass(area: Area, selection: str) -> dict[str, Any]:
    body = urllib.parse.urlencode({"data": query(area, selection)}).encode()
    for mirror in MIRRORS:
        try:
            with urllib.request.urlopen(mirror, data=body, timeout=300) as response:
                result: dict[str, Any] = json.load(response)
            if "remark" not in result:  # a runtime error (out of memory) comes as a remark
                return result
            print(f"{mirror}: {result['remark']}", file=sys.stderr)
        except (OSError, ValueError) as error:
            print(f"{mirror}: {error}", file=sys.stderr)
    raise SystemExit("every Overpass mirror failed")


def _fetch(area: Area, part: int, release_only: bool) -> bytes:
    pinned = _pins(area)[part]
    urls = RELEASE_ASSETS.get(area.name)
    data = _from_release(urls[part], pinned) if urls else None
    if data is None:
        if release_only:
            raise SystemExit("the release asset could not be fetched and --release-only is set")
        selections = list(SELECTIONS.values())[part]
        data = normalise([_overpass(area, s) for s in selections])
    return data


def main() -> None:
    truststore.inject_into_ssl()  # the OS trust store, as curl uses (corporate proxies)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    parser.add_argument("--release-only", action="store_true", help="never call Overpass (CI)")
    args = parser.parse_args()
    area = AREAS[args.area]
    for part, (path, pinned) in enumerate(zip(extract_paths(area), _pins(area), strict=True)):
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == pinned:
            print(f"{path} already matches the pinned checksum")
            continue
        data = _fetch(area, part, args.release_only)
        digest = hashlib.sha256(data).hexdigest()
        if digest != pinned:
            raise SystemExit(f"{path.name}: checksum mismatch: got {digest}, pinned {pinned}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"{path} ({len(data)} bytes, sha256 {digest})")


if __name__ == "__main__":
    main()
