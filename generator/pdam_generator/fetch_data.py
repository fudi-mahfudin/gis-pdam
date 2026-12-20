"""`just fetch-data`: download the published Karawaci GeoPackage and verify its checksum.

The dataset is the generator's output for the pinned OSM snapshot and the default seed,
published as a GitHub Release asset (dummy-data.md § Generator, Distribution). Its SHA-256
is committed in areas.py, so a download that does not match is refused.
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

import truststore

from pdam_generator.areas import AREAS

OUT_DIR = Path(__file__).parent.parent / "out"


class ChecksumMismatchError(Exception):
    pass


def download(url: str, sha256: str, out: Path) -> None:
    """Fetch `url` to `out` if its SHA-256 is `sha256`; otherwise nothing is written."""
    with urllib.request.urlopen(url, timeout=300) as response:
        data: bytes = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise ChecksumMismatchError(f"{url}: sha256 {digest}, published {sha256}")
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".partial")
    partial.write_bytes(data)
    partial.replace(out)


def main() -> None:
    truststore.inject_into_ssl()  # the OS trust store, as curl uses (corporate proxies)
    parser = argparse.ArgumentParser(prog="fetch-data", description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    parser.add_argument("--out", type=Path, help="default: generator/out/<area>.gpkg")
    args = parser.parse_args()
    area = AREAS[args.area]
    out = args.out or OUT_DIR / f"{area.name}.gpkg"
    if not area.dataset_sha256:
        # Nothing published to fetch yet (issue 20); CI's Karawaci load test then skips.
        print(f"the {area.name} dataset is not published yet (areas.py): skipped", file=sys.stderr)
        return
    try:
        download(area.dataset_url, area.dataset_sha256, out)
    except (OSError, ChecksumMismatchError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    print(f"{out}  sha256 {area.dataset_sha256} (verified)")


if __name__ == "__main__":
    main()
