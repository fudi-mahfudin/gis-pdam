"""The save and delete round-trip scenario (S8): the form's PATCH, and deleting a Valve between
two matching Pipes, which merges them, each until its change set has arrived.

Each client works in its own strip of the dataset (as `edits` does). For a delete it first
places the Valve on a Pipe (untimed), so the two pieces match and the delete merges them.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pdam_perf.client import Client
from pdam_perf.edits import VALVE, Bbox, split_points, strips

# Writes per client: half saves (PATCH), half deletes with a merge.
SAVES_PER_CLIENT = 20


def _timed(client: Client, method: str, path: str, body: object | None = None) -> float:
    started = time.perf_counter()
    client.send_json(method, path, body)
    return time.perf_counter() - started


def save_and_delete_round_trips(client: Client, strip: Bbox) -> list[float]:
    bbox = ",".join(str(v) for v in strip)
    collection = client.get_json(f"/api/pipes?bbox={bbox}")
    timings = []
    for i, (pipe, version, middle) in enumerate(split_points(collection)):
        if i == SAVES_PER_CLIENT:
            break
        if i % 2 == 0:
            body = {"version": version, "attributes": {"notes": "perf: saved"}}
            took = _timed(client, "PATCH", f"/api/pipes/{pipe}", body)
        else:
            placed: Any = client.post_json(
                f"/api/pipes/{pipe}/insert-node",
                {"version": version, "point": middle, "node": VALVE},
            )
            [valve] = placed["created"]["nodes"]
            path = f"/api/nodes/{valve['id']}?version={valve['properties']['version']}"
            took = _timed(client, "DELETE", path)
        timings.append(took)
    return timings


def saves_and_deletes(clients: list[Client], bbox: Bbox) -> list[float]:
    """Every client saves and deletes at once, each in its own strip of `bbox`."""
    with ThreadPoolExecutor(len(clients)) as pool:
        timings = pool.map(save_and_delete_round_trips, clients, strips(bbox, len(clients)))
    return [t for client_timings in timings for t in client_timings]
