"""Generate the fixture area: `python -m tests.run_fixture OSM_JSON OUT_GPKG SEED [unpublished]`
(`unpublished`: as an area that is never published, like the city scale)."""

import dataclasses
import json
import sys
from pathlib import Path

from pdam_generator.generate import generate
from tests.conftest import fixture_area

if __name__ == "__main__":
    osm_file, out, seed = sys.argv[1:4]
    area = fixture_area()
    if sys.argv[4:] == ["unpublished"]:
        area = dataclasses.replace(area, published=False)
    generate(json.loads(Path(osm_file).read_text()), area, int(seed), Path(out))
