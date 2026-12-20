"""`just gen-data [--area karawaci] [--seed N]`: write the area's GeoPackage."""

import argparse
import hashlib
import json
from pathlib import Path

from pdam_generator.areas import AREAS
from pdam_generator.fetch import extract_path
from pdam_generator.generate import generate

DEFAULT_SEED = 20261220
OUT_DIR = Path(__file__).parent.parent / "out"


def main() -> None:
    parser = argparse.ArgumentParser(prog="gen-data", description=__doc__)
    parser.add_argument("--area", choices=sorted(AREAS), default="karawaci")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, help="default: generator/out/<area>.gpkg")
    args = parser.parse_args()
    area = AREAS[args.area]
    source = extract_path(area)
    if not source.exists():
        raise SystemExit(f"{source} is missing: run `just fetch-osm` first")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != area.extract_sha256:
        raise SystemExit(f"{source} does not match the pinned snapshot checksum")
    out = args.out or OUT_DIR / f"{area.name}.gpkg"
    generate(json.loads(data), area, args.seed, out)
    print(f"{out}  sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
