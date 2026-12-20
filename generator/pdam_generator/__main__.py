"""`just gen-data [--area karawaci] [--seed N]`: write the area's GeoPackage."""

import argparse
import hashlib
from pathlib import Path

from pdam_generator.areas import AREAS
from pdam_generator.fetch import extract_paths, read_pinned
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
    missing = [str(p) for p in extract_paths(area) if not p.exists()]
    if missing:
        raise SystemExit(f"{', '.join(missing)} missing: run `just fetch-osm` first")
    try:
        doc = read_pinned(area)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    out = args.out or OUT_DIR / f"{area.name}.gpkg"
    generate(doc, area, args.seed, out)
    print(f"{out}  sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
