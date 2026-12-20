"""The Validation Report under load (slices.md § S12 Perf): the whole network, every check."""

from pdam_perf.client import Client
from pdam_perf.scenarios import Run, each_client

# Runs of the report per client: enough for a p95 over 5 clients.
RUNS = 4


def validation_report(run: Run) -> list[float]:
    """Each client runs Validate again and again (an Editor's action: the perf user is one)."""

    def work(client: Client, _: int) -> list[float]:
        return [client.timed_post("/api/validation", {}) for _ in range(RUNS)]

    return each_client(run, work)
