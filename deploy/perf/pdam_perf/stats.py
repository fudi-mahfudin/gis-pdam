"""Percentiles and the result table of a perf run."""

import math
from dataclasses import dataclass


def percentile(samples: list[float], share: float) -> float:
    """The nearest-rank percentile: the smallest sample at or above `share` of them."""
    ordered = sorted(samples)
    return ordered[max(math.ceil(share * len(ordered)) - 1, 0)]


def p95(samples: list[float]) -> float:
    return percentile(samples, 0.95)


@dataclass(frozen=True)
class Result:
    """The timings (seconds) of one scenario and its p95 target (seconds)."""

    scenario: str
    samples: list[float]
    target: float

    @property
    def ok(self) -> bool:
        return p95(self.samples) <= self.target


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:.0f}"


def report(results: list[Result]) -> tuple[list[str], bool]:
    """The result table (times in ms) and whether every scenario met its target."""
    row = "{:<20} {:>6} {:>8} {:>8} {:>8}  {}"
    lines = [row.format("scenario", "n", "p50", "p95", "target", "result")]
    for r in results:
        lines.append(
            row.format(
                r.scenario,
                len(r.samples),
                _ms(percentile(r.samples, 0.5)),
                _ms(p95(r.samples)),
                _ms(r.target),
                "ok" if r.ok else "MISS",
            )
        )
    return lines, all(r.ok for r in results)
