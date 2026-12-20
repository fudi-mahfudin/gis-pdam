"""The move-to-nearest round trip (S9): "Move n Customers to nearest Pipe and retry" on a Pipe
with at most 20 Customers, then abandoning it, until both change sets have arrived.

Each client works in its own strip of the dataset (as `edits` does) and finds its Pipes with
Customers first (untimed). A fix `db/` rejects (NO_PIPE_NEARBY, or a Pipe another client just
abandoned) is a real answer but no round trip of the fix, so it is not timed.
"""

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pdam_perf.client import Client
from pdam_perf.edits import Bbox, strips

# Fixes per client, and the most Customers on one Pipe (slices.md § S9 Perf).
MOVES_PER_CLIENT = 10
MAX_CUSTOMERS = 20


def _pipes_with_customers(client: Client, strip: Bbox) -> Iterator[tuple[int, int]]:
    """(id, version) of the strip's Distribution Pipes with 1 to MAX_CUSTOMERS Customers."""
    bbox = ",".join(str(v) for v in strip)
    collection: Any = client.get_json(f"/api/pipes?bbox={bbox}")
    for pipe in collection["features"]:
        if pipe["properties"]["pipe_class"] != "Distribution":
            continue
        customers: Any = client.get_json(f"/api/pipes/{pipe['id']}/customers")
        if 0 < len(customers) <= MAX_CUSTOMERS:
            yield pipe["id"], pipe["properties"]["version"]


def move_round_trips(client: Client, strip: Bbox) -> list[float]:
    timings: list[float] = []
    for pipe, version in _pipes_with_customers(client, strip):
        if len(timings) == MOVES_PER_CLIENT:
            break
        body = {
            "pipe_id": pipe,
            "retry": {
                "operation": "updatePipe",
                "version": version,
                "attributes": {"asset_status": "Abandoned"},
            },
        }
        started = time.perf_counter()
        try:
            client.post_json("/api/customers/move-to-nearest", body)
        except RuntimeError:
            continue
        timings.append(time.perf_counter() - started)
    return timings


def moves(clients: list[Client], bbox: Bbox) -> list[float]:
    """Every client moves Customers and abandons their Pipes at once, each in its own strip."""
    with ThreadPoolExecutor(len(clients)) as pool:
        timings = pool.map(move_round_trips, clients, strips(bbox, len(clients)))
    return [t for client_timings in timings for t in client_timings]
