"""Valve Isolation and trace under load (slices.md § S10, S11 Perf), on In Service Tertiary
Pipes."""

import json
import random

from pdam_perf.client import Client
from pdam_perf.scenarios import Run, each_client

BREAKS = 20
# Pipe ids are probed at random below this; the Load numbers Pipes from 1.
PROBED_IDS = 10_000


def tertiary_pipes(client: Client, count: int) -> list[int]:
    """`count` In Service Tertiary Pipes, found by asking for random ids (an untimed setup)."""
    found: list[int] = []
    for pipe_id in random.Random(0).sample(range(1, PROBED_IDS), PROBED_IDS - 1):
        try:
            pipe = json.loads(client.get(f"/api/pipes/{pipe_id}"))
        except RuntimeError:
            continue
        if pipe["distribution_order"] == "Tertiary" and pipe["asset_status"] == "In Service":
            found.append(pipe_id)
        if len(found) == count:
            break
    return found


def valve_isolation(run: Run) -> list[float]:
    """Each client isolates every break, in its own order: the Valves, Pipes and Customers."""
    breaks = tertiary_pipes(run.client(), BREAKS)
    if not breaks:
        raise RuntimeError("no In Service Tertiary Pipe found")

    def work(client: Client, seed: int) -> list[float]:
        order = random.Random(seed).sample(breaks, len(breaks))
        return [
            client.timed_post(
                "/api/analysis/isolation", {"pipe_id": pipe_id, "failed_valve_ids": []}
            )
            for pipe_id in order
        ]

    return each_client(run, work)


def trace(run: Run) -> list[float]:
    """Each client traces Upstream and Downstream from every Pipe, in its own order."""
    pipes = tertiary_pipes(run.client(), BREAKS)
    if not pipes:
        raise RuntimeError("no In Service Tertiary Pipe found")
    traces = [(pipe_id, d) for pipe_id in pipes for d in ("upstream", "downstream")]

    def work(client: Client, seed: int) -> list[float]:
        order = random.Random(seed).sample(traces, len(traces))
        return [
            client.timed_post(
                "/api/analysis/trace",
                {"feature": {"layer": "pipes", "id": pipe_id}, "direction": direction},
            )
            for pipe_id, direction in order
        ]

    return each_client(run, work)
