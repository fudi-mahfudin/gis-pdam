"""The edit round-trip scenario (S7): an Editor's write and its change set, as the browser sends it.

Each client works in its own strip of the dataset, so no two clients split the same Pipe, and
uses every Pipe once, with the version the snapping GeoJSON gave it (rule 11).
"""

import itertools
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pdam_perf.client import Client

# Writes per client: half Place Valve, half Draw Pipe into a Pipe (a tee and a free-end Junction).
EDITS_PER_CLIENT = 20
VALVE = {
    "node_type": "Valve",
    "asset_status": "In Service",
    "valve_kind": "Gate",
    "normal_position": "Open",
    "operable": True,
}
NEW_PIPE = {
    "pipe_class": "Distribution",
    "distribution_order": "Tertiary",
    "material": "PVC",
    "nominal_diameter_mm": 100,
    "asset_status": "In Service",
}
# A free end about 20 m from the Pipe the drawing ends on.
FREE_END_OFFSET = 0.0002
# Segments shorter than about 1 m are left out: the split point must keep clear of the Nodes.
MIN_SEGMENT = 1e-5

type Bbox = tuple[float, float, float, float]


def strips(bbox: Bbox, count: int) -> list[Bbox]:
    """`bbox` cut into `count` side-by-side strips, west to east."""
    west, south, east, north = bbox
    width = (east - west) / count
    return [(west + i * width, south, west + (i + 1) * width, north) for i in range(count)]


def split_points(collection: Any) -> Iterator[tuple[int, int, list[float]]]:
    """(id, version, middle of the longest segment) of each Distribution Pipe."""
    for pipe in collection["features"]:
        if pipe["properties"]["pipe_class"] != "Distribution":
            continue
        line = pipe["geometry"]["coordinates"]
        a, b = max(itertools.pairwise(line), key=lambda s: _length(*s))
        if _length(a, b) >= MIN_SEGMENT:
            middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
            yield pipe["id"], pipe["properties"]["version"], middle


def _length(a: list[float], b: list[float]) -> float:
    return float(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5)


def _timed_post(client: Client, path: str, body: object) -> float:
    started = time.perf_counter()
    client.post_json(path, body)
    return time.perf_counter() - started


def edit_round_trips(client: Client, strip: Bbox) -> list[float]:
    bbox = ",".join(str(v) for v in strip)
    collection = client.get_json(f"/api/pipes?bbox={bbox}")
    timings = []
    for i, (pipe, version, middle) in enumerate(split_points(collection)):
        if i == EDITS_PER_CLIENT:
            break
        if i % 2 == 0:
            body: dict[str, Any] = {"version": version, "point": middle, "node": VALVE}
            path = f"/api/pipes/{pipe}/insert-node"
        else:
            free = [middle[0] + FREE_END_OFFSET, middle[1] + FREE_END_OFFSET]
            geometry = {"type": "LineString", "coordinates": [free, middle]}
            end = {"pipe_id": pipe, "version": version}
            body = {"attributes": NEW_PIPE, "geometry": geometry, "start": {}, "end": end}
            path = "/api/pipes"
        timings.append(_timed_post(client, path, body))
    return timings


def edits(clients: list[Client], bbox: Bbox) -> list[float]:
    """Every client makes its edits at once, each in its own strip of `bbox`."""
    with ThreadPoolExecutor(len(clients)) as pool:
        timings = pool.map(edit_round_trips, clients, strips(bbox, len(clients)))
    return [t for client_timings in timings for t in client_timings]
