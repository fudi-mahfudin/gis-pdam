"""Fetch the pinned OSM extract of an area: `just fetch-osm`.

Raw OSM is ODbL and not committed. The normalised extract is published once as GitHub
Release assets, which are tried first (CI uses only these and never calls Overpass).
Overpass is the fallback, and the way the extract was made: it returns the area as it was at
the pinned snapshot (`date:`); the response is normalised (sorted, no server timestamps) so
that its SHA-256 is stable, and the checksum is verified against the one pinned in areas.py.

An extract is two files: `network` (boundaries and the road classes we pipe, S3) and
`context` (buildings, service roads and the landuse where no Customer lives, S4). The public
mirrors run out of memory (or time out) on one query for everything, so `context` is fetched
as one query per selection and quarter of the area, and the elements are merged before
normalising.
"""

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

import truststore

from pdam_generator import overpass
from pdam_generator.areas import AREAS, Area

DATA_DIR = Path(__file__).parent.parent / "data" / "osm"
_RELEASE = "https://github.com/fudi-mahfudin/gis-pdam/releases/download/osm-karawaci-20261220/"
RELEASE_ASSETS = {
    "karawaci": (
        _RELEASE + "osm-karawaci-20261220.json",
        _RELEASE + "osm-karawaci-context-20261220.json",
    ),
}
BBOX = {
    "karawaci": "-6.225,106.565,-6.150,106.650",
    "kota-tangerang": "-6.260,106.548,-6.095,106.752",
}
HIGHWAYS = "trunk|primary|secondary|tertiary|residential|living_street"
EXCLUDED_LANDUSE = "industrial|cemetery|reservoir|basin"
CONTEXT = [
    'way["building"]',
    'rel["building"]',
    'way["highway"="service"]',
    f'way["landuse"~"^({EXCLUDED_LANDUSE})$"]',
    f'rel["landuse"~"^({EXCLUDED_LANDUSE})$"]',
    'way["natural"="water"]',
    'rel["natural"="water"]',
]


def _quarters(bbox: str) -> list[str]:
    """The bbox (south,west,north,east) cut in four: the mirrors run out of memory on the
    buildings (or building relations) of the whole area in one query."""
    s, w, n, e = (float(v) for v in bbox.split(","))
    ms, mw = (s + n) / 2, (w + e) / 2
    boxes = [(s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)]
    return [",".join(f"{v:.4f}" for v in box) for box in boxes]


def _boxes(area: Area) -> list[str]:
    """Karawaci by quarter; the city (about five times its bbox) by sixteenth, so each box
    is smaller than a Karawaci quarter was."""
    quarters = _quarters(BBOX[area.name])
    return quarters if area.published else [b for q in quarters for b in _quarters(q)]


def selections(area: Area, part: int) -> list[str]:
    """The Overpass statements of one file of the extract, one query each."""
    if part == 0 and area.published:
        return [
            '(rel["boundary"="administrative"]["admin_level"~"^(6|7)$"];\n'
            f' way["highway"~"^({HIGHWAYS})$"];);\n'
        ]
    if part == 0:  # the city: the kota boundary too, and every statement boxed
        return [
            f'(rel["boundary"="administrative"]["admin_level"~"^(5|6|7)$"]({box});\n'
            f' way["highway"~"^({HIGHWAYS})$"]({box}););\n'
            for box in _boxes(area)
        ]
    if area.published:
        return [f"{c}({box});\n" for c in CONTEXT for box in _boxes(area)]
    # The city: one union per box (the queueing on busy mirrors, not the size, is what makes
    # its 112 single-selection queries slow); a box a mirror refuses is still split.
    return ["(" + "".join(f"{c}({box}); " for c in CONTEXT) + ");\n" for box in _boxes(area)]


def is_dated(area: Area, part: int) -> bool:
    """Only the published `network` file is an attic (`date:`) query (see query())."""
    return part == 0 and area.published


_TYPE_ORDER = {"node": 0, "way": 1, "relation": 2}


def extract_paths(area: Area) -> tuple[Path, Path]:
    """The `network` and `context` files of the area's extract."""
    return DATA_DIR / f"{area.name}.json", DATA_DIR / f"{area.name}-context.json"


def _pins(area: Area) -> tuple[str, str]:
    return area.extract_sha256, area.context_sha256


def query(area: Area, selection: str, dated: bool = True) -> str:
    """`dated` asks for the area as it was at the snapshot (Overpass attic data). The public
    mirrors run out of memory on attic queries for the `context` selections, so those are
    fetched undated, right after the snapshot (2026-12-20); the published release asset is
    what pins them, not the query."""
    date = f'[date:"{area.snapshot}"]' if dated else ""
    return (
        f"[out:json][timeout:180]{date}[bbox:{BBOX[area.name]}];\n"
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
    a node can belong to a road and a building). An unpublished area (the city scale) has
    no pins and is read as fetched."""
    elements: dict[tuple[str, int], Any] = {}
    for path, pinned in zip(extract_paths(area), _pins(area), strict=True):
        data = path.read_bytes()
        if area.published and hashlib.sha256(data).hexdigest() != pinned:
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


def _overpass(area: Area, selection: str, dated: bool) -> dict[str, Any]:
    return overpass.post(query(area, selection, dated))


_BOX = re.compile(r"\((-?[\d.]+,-?[\d.]+,-?[\d.]+,-?[\d.]+)\);")


def _overpass_split(area: Area, selection: str, dated: bool, depth: int = 0) -> dict[str, Any]:
    """One selection; if every mirror fails (out of memory, timeout), its bbox is cut in
    four and the pieces are merged (normalise() deduplicates, so the result is the same)."""
    try:
        return _overpass(area, selection, dated)
    except SystemExit:
        match = _BOX.search(selection)
        if match is None or depth >= 2:
            raise
    print(f"splitting {match.group(1)} (depth {depth + 1})", file=sys.stderr)
    elements: list[Any] = []
    for box in _quarters(match.group(1)):
        piece = selection.replace(match.group(0), f"({box});")
        elements += _overpass_split(area, piece, dated, depth + 1)["elements"]
    return {"elements": elements}


def _fetch(area: Area, part: int, release_only: bool) -> bytes:
    pinned = _pins(area)[part]
    urls = RELEASE_ASSETS.get(area.name) if area.published else None
    data = _from_release(urls[part], pinned) if urls else None
    if data is None:
        if release_only:
            raise SystemExit("the release asset could not be fetched and --release-only is set")
        data = normalise(_overpass_cached(area, part))
    return data


def _overpass_cached(area: Area, part: int) -> list[dict[str, Any]]:
    """One response per selection, each kept on disk as it arrives, so a run that fails on
    a flaky mirror resumes where it stopped (normalise() deduplicates and sorts, so the
    result does not depend on which run fetched which piece)."""
    cache = DATA_DIR / f".parts-{area.name}-{part}"
    cache.mkdir(parents=True, exist_ok=True)
    responses = []
    for i, selection in enumerate(selections(area, part)):
        piece = cache / f"{i}.json"
        if not piece.exists():
            print(f"query {i + 1}/{len(selections(area, part))}", file=sys.stderr)
            tmp = piece.with_suffix(".tmp")
            tmp.write_text(json.dumps(_overpass_split(area, selection, dated=is_dated(area, part))))
            tmp.rename(piece)
        responses.append(json.loads(piece.read_text()))
    return responses


def _save(area: Area, part: int, release_only: bool) -> None:
    """Fetch one file of the extract unless it is already there, and verify its checksum."""
    path, pinned = extract_paths(area)[part], _pins(area)[part]
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == pinned:
        print(f"{path} already matches the pinned checksum")
        return
    if not area.published and path.exists():
        # Never pinned (city scale): delete the file (and .parts-*) to fetch it afresh.
        print(f"{path} exists (unpinned, not refetched)")
        return
    if not pinned and release_only:
        # Nothing published to fetch yet; the tests that need this file skip.
        print(f"{path.name} is not pinned yet (areas.py): skipped")
        return
    data = _fetch(area, part, release_only)
    digest = hashlib.sha256(data).hexdigest()
    if pinned and digest != pinned:
        raise SystemExit(f"{path.name}: checksum mismatch: got {digest}, pinned {pinned}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(f"{path} ({len(data)} bytes, sha256 {digest})")
    if not pinned and area.published:
        # A new extract (a new area or snapshot) is pinned once, by hand, from this digest.
        print(f"not pinned yet: put sha256 {digest} in areas.py and publish the file")


def main() -> None:
    truststore.inject_into_ssl()  # the OS trust store, as curl uses (corporate proxies)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    parser.add_argument("--release-only", action="store_true", help="never call Overpass (CI)")
    args = parser.parse_args()
    for part in range(len(extract_paths(AREAS[args.area]))):
        _save(AREAS[args.area], part, args.release_only)


if __name__ == "__main__":
    main()
