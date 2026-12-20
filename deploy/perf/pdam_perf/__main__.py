"""`python -m pdam_perf --base-url URL --username U --password P [--dataset karawaci|city]
[--load-seconds S]`.

Runs every scenario with 5 concurrent clients, prints p50/p95 per scenario against the
dataset's column of prd.md § Non-functional requirements, and exits 1 if any target is
missed. `just perf` starts a stack for it, loads the dataset and passes the Load's time.
"""

import argparse
import sys
from collections.abc import Callable

from pdam_perf import isolation, scenarios, validation
from pdam_perf.scenarios import Dataset
from pdam_perf.stats import Result, report

KARAWACI_BBOX = (106.6009, -6.2117, 106.6342, -6.1540)
DATASETS = {
    "karawaci": Dataset(KARAWACI_BBOX, KARAWACI_BBOX, None, "KRW"),
    # Kota Tangerang (rel 7641583). About 600 tiles per client, as many as Karawaci's 480;
    # the edits run in Karawaci, which the city contains.
    "city": Dataset((106.5514, -6.2577, 106.7487, -6.0972), KARAWACI_BBOX, 600, "TNG"),
}

# Scenario → (its function, its p95 targets in seconds: {dataset: target}). The trace has no
# row of its own in the NFR table: it is held to Valve Isolation's.
Work = Callable[[scenarios.Run], list[float]]
SCENARIOS: dict[str, tuple[Work, dict[str, float]]] = {
    "tile": (scenarios.tiles, {"karawaci": 0.300, "city": 0.800}),
    "initial map load": (scenarios.initial_map_load, {"karawaci": 3.0, "city": 3.0}),
    "search-as-you-type": (scenarios.search_as_you_type, {"karawaci": 0.200, "city": 0.300}),
    "zone summary": (scenarios.zone_summary, {"karawaci": 2.0, "city": 10.0}),
    "valve isolation": (isolation.valve_isolation, {"karawaci": 1.0, "city": 3.0}),
    "trace": (isolation.trace, {"karawaci": 1.0, "city": 3.0}),
    "validation report": (validation.validation_report, {"karawaci": 10.0, "city": 60.0}),
    # Last: they change the network the other scenarios read.
    "edit round-trip": (scenarios.edit_round_trip, {"karawaci": 0.500, "city": 1.0}),
    "save/delete trip": (scenarios.save_and_delete_round_trip, {"karawaci": 0.500, "city": 1.0}),
    "move-to-nearest trip": (scenarios.move_to_nearest_round_trip, {"karawaci": 0.5, "city": 1.0}),
}
# `load-data` (one transaction) is timed by `just perf` before the scenarios run.
LOAD_TARGETS = {"karawaci": 300.0, "city": 1800.0}


def target(scenario: str, dataset: str) -> float:
    """The p95 target of `scenario` on `dataset`, in seconds."""
    if scenario == "load-data":
        return LOAD_TARGETS[dataset]
    return SCENARIOS[scenario][1][dataset]


def load_result(seconds: float | None, dataset: str) -> list[Result]:
    """The Load's row of the table, if it was timed."""
    return [] if seconds is None else [Result("load-data", [seconds], target("load-data", dataset))]


def measure(name: str, work: Work, run: scenarios.Run, target: float) -> Result:
    """Run one scenario; one that fails (an HTTP error, say) is a missed row, not the end of
    the run, so the other scenarios are still measured."""
    try:
        samples = work(run)
    except (RuntimeError, OSError) as error:
        return Result(name, [], target, error=str(error))
    return Result(name, samples, target)


def main() -> int:
    parser = argparse.ArgumentParser(prog="pdam_perf", description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="karawaci")
    parser.add_argument("--clients", type=int, default=5)
    parser.add_argument("--load-seconds", type=float, help="how long `load-data` took")
    args = parser.parse_args()
    run = scenarios.Run(
        args.base_url, args.username, args.password, args.clients, DATASETS[args.dataset]
    )
    results = load_result(args.load_seconds, args.dataset)
    for name, (work, targets) in SCENARIOS.items():
        results.append(measure(name, work, run, targets[args.dataset]))
        sys.stderr.write(f"{name}: done\n")
    lines, ok = report(results)
    header = f"just perf: dataset {args.dataset}, {args.clients} concurrent clients, times in ms"
    sys.stdout.write("\n".join([header, *lines]) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
