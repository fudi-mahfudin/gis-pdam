"""Which Nodes go on each chain, and where (dummy-data.md § Valves, § Hydrants, § Pumps).

Each rule proposes candidates (position along the chain, priority, minimum gap). layout.py
keeps them in priority order where they fit, so a boundary Node is never displaced.
"""

import math
import random
from collections import defaultdict
from dataclasses import dataclass

from pdam_generator import attributes as attr
from pdam_generator.model import Node, PipeSpec
from pdam_generator.roads import Chain, Coord

HYDRANT = "hydrant"  # a Junction with a Hydrant stub, built by layout.py
TEE_VALVE_M = 3.0
WASHOUT_M = 2.0
WASHOUT_SHARE = 0.3
EXTRA_VALVE_EVERY_M = 500.0
AIR_RELEASE_EVERY_M = 1000.0
HYDRANT_EVERY_M = 300.0


@dataclass(frozen=True)
class Candidate:
    position: float
    priority: int
    gap: float
    node: Node | str  # a Node template, or HYDRANT


@dataclass(frozen=True)
class Plan:
    chains: list[Chain]
    specs: list[PipeSpec]
    main: int  # index of the Reservoir main chain
    reservoir: Coord
    dist: dict[Coord, float]


def _from(chain: Chain, vertex: Coord, metres: float) -> float:
    return metres if chain.start == vertex else chain.line.length - metres


def main_line(plan: Plan, metered_zone: str, rng: random.Random) -> list[Candidate]:
    """Reservoir → Pump → Check Valve → the Reservoir Zone's Bulk Meter → the mains."""
    chain, spec = plan.chains[plan.main], plan.specs[plan.main]
    nodes = [
        (8.0, attr.pump(450.0, 45.0, 2023)),
        (14.0, attr.valve(spec, "Check")),
        (20.0, attr.bulk_meter(spec, metered_zone, rng)),
    ]
    return [Candidate(_from(chain, plan.reservoir, m), 1, 1.0, n) for m, n in nodes]


def _downstream_sign(plan: Plan, chain: Chain) -> float:
    return 1.0 if plan.dist.get(chain.end, 0.0) >= plan.dist.get(chain.start, 0.0) else -1.0


def _primary_mains(plan: Plan, min_length: float) -> list[int]:
    return [
        i
        for i, c in enumerate(plan.chains)
        if c.order == "Primary" and i != plan.main and c.line.length >= min_length
    ]


def booster_and_prv(plan: Plan) -> dict[int, list[Candidate]]:
    """A booster Pump (with its Check Valve) on the southernmost Primary main, and a PRV on
    the Primary main farthest from the Reservoir."""
    found: dict[int, list[Candidate]] = defaultdict(list)
    mains = _primary_mains(plan, 60.0)
    if not mains:
        return found
    booster = min(mains, key=lambda i: (plan.chains[i].line.centroid.y, i))
    chain, spec = plan.chains[booster], plan.specs[booster]
    middle = chain.line.length / 2
    found[booster] += [
        Candidate(middle, 2, 1.0, attr.pump(150.0, 25.0, 2023)),
        Candidate(middle + 5.0 * _downstream_sign(plan, chain), 2, 1.0, attr.valve(spec, "Check")),
    ]
    far = [i for i in mains if i != booster]
    if far:
        prv = max(
            far,
            key=lambda i: (math.dist(plan.chains[i].line.centroid.coords[0], plan.reservoir), -i),
        )
        found[prv].append(
            Candidate(plan.chains[prv].line.length / 2, 2, 1.0, attr.valve(plan.specs[prv], "PRV"))
        )
    return found


def _legs(chains: list[Chain]) -> dict[Coord, list[tuple[int, int]]]:
    """Vertex → (chain index, 0 for the chain's start or 1 for its end)."""
    legs: dict[Coord, list[tuple[int, int]]] = defaultdict(list)
    for i, chain in enumerate(chains):
        legs[chain.start].append((i, 0))
        legs[chain.end].append((i, 1))
    return legs


def _at_end(chain: Chain, side: int, metres: float) -> float:
    return metres if side == 0 else chain.line.length - metres


def tee_valves(plan: Plan, rng: random.Random) -> dict[int, list[Candidate]]:
    """At every tee, an isolating Valve ~3 m out on every leg but one (never the feed)."""
    found: dict[int, list[Candidate]] = defaultdict(list)
    legs = _legs(plan.chains)
    for vertex in sorted(legs):
        if len(legs[vertex]) < 3:
            continue
        feed = [leg for leg in legs[vertex] if leg[0] == plan.main]
        skip = feed[0] if feed else rng.choice(legs[vertex])
        for i, side in legs[vertex]:
            chain = plan.chains[i]
            if (i, side) != skip and chain.line.length >= 8.0:
                valve = attr.isolating_valve(plan.specs[i], rng)
                found[i].append(Candidate(_at_end(chain, side, TEE_VALVE_M), 3, 1.0, valve))
    return found


def washouts(plan: Plan, rng: random.Random) -> dict[int, list[Candidate]]:
    """A Washout ~2 m before ~30% of the Tertiary and Pelayanan dead ends."""
    found: dict[int, list[Candidate]] = defaultdict(list)
    legs = _legs(plan.chains)
    for vertex in sorted(legs):
        if len(legs[vertex]) != 1 or vertex == plan.reservoir:
            continue
        i, side = legs[vertex][0]
        chain = plan.chains[i]
        eligible = chain.order in ("Tertiary", "Pelayanan") and chain.line.length >= 8.0
        if eligible and rng.random() < WASHOUT_SHARE:
            node = attr.valve(plan.specs[i], "Washout")
            found[i].append(Candidate(_at_end(chain, side, WASHOUT_M), 4, 1.0, node))
    return found


def extra_valves(plan: Plan, rng: random.Random) -> dict[int, list[Candidate]]:
    """An isolating Valve every ~500 m along long Primary and Secondary Pipes."""
    found: dict[int, list[Candidate]] = defaultdict(list)
    for i, chain in enumerate(plan.chains):
        if chain.order not in ("Primary", "Secondary") or i == plan.main:
            continue
        k = 1
        while k * EXTRA_VALVE_EVERY_M < chain.line.length - 100.0:
            node = attr.isolating_valve(plan.specs[i], rng)
            found[i].append(Candidate(k * EXTRA_VALVE_EVERY_M, 5, 5.0, node))
            k += 1
    return found


def _every(
    plan: Plan, orders: tuple[str, ...], spacing: float, offset: float
) -> list[tuple[int, float]]:
    """(chain, position) every `spacing` metres of cumulative length over the chains of
    `orders`, so short chains still get their share."""
    marks, walked, due = [], 0.0, offset
    for i, chain in enumerate(plan.chains):
        if chain.order not in orders or i == plan.main:
            continue
        length = chain.line.length
        while due < walked + length:
            marks.append((i, due - walked))
            due += spacing
        walked += length
    return marks


def air_releases(plan: Plan) -> dict[int, list[Candidate]]:
    found: dict[int, list[Candidate]] = defaultdict(list)
    for i, position in _every(plan, ("Primary",), AIR_RELEASE_EVERY_M, AIR_RELEASE_EVERY_M / 2):
        found[i].append(Candidate(position, 6, 5.0, attr.valve(plan.specs[i], "Air Release")))
    return found


def hydrants(plan: Plan) -> dict[int, list[Candidate]]:
    found: dict[int, list[Candidate]] = defaultdict(list)
    orders = ("Primary", "Secondary", "Tertiary")
    for i, position in _every(plan, orders, HYDRANT_EVERY_M, HYDRANT_EVERY_M / 2):
        found[i].append(Candidate(position, 7, 8.0, HYDRANT))
    return found
