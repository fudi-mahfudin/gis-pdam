"""`python -m pdam_perf --base-url URL --username U --password P [--dataset karawaci]`.

Runs every scenario with 5 concurrent clients, prints p50/p95 per scenario against its target,
and exits 1 if any target is missed. `just perf` starts a stack for it and loads the dataset.
"""

import argparse
import sys
from collections.abc import Callable

from pdam_perf import isolation, scenarios, validation
from pdam_perf.stats import Result, report

# The lon/lat bbox of each dataset's Zones (west, south, east, north).
DATASETS = {"karawaci": (106.6009, -6.2117, 106.6342, -6.1540)}

# Scenario → (its function, the Karawaci p95 target in seconds: prd.md § Non-functional).
SCENARIOS: dict[str, tuple[Callable[[scenarios.Run], list[float]], float]] = {
    "tile": (scenarios.tiles, 0.300),
    "initial map load": (scenarios.initial_map_load, 3.0),
    "search-as-you-type": (scenarios.search_as_you_type, 0.200),
    "zone summary": (scenarios.zone_summary, 2.0),
    "valve isolation": (isolation.valve_isolation, 1.0),
    "trace": (isolation.trace, 1.0),
    "validation report": (validation.validation_report, 10.0),
    # Last: they change the network the other scenarios read.
    "edit round-trip": (scenarios.edit_round_trip, 0.500),
    "save/delete trip": (scenarios.save_and_delete_round_trip, 0.500),
    "move-to-nearest trip": (scenarios.move_to_nearest_round_trip, 0.500),
}


def main() -> int:
    parser = argparse.ArgumentParser(prog="pdam_perf", description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="karawaci")
    parser.add_argument("--clients", type=int, default=5)
    args = parser.parse_args()
    run = scenarios.Run(
        args.base_url, args.username, args.password, args.clients, DATASETS[args.dataset]
    )
    results = [Result(name, work(run), target) for name, (work, target) in SCENARIOS.items()]
    lines, ok = report(results)
    header = f"just perf: dataset {args.dataset}, {args.clients} concurrent clients, times in ms"
    sys.stdout.write("\n".join([header, *lines]) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
