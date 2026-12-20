"""The Asset Status mix (dummy-data.md § Asset Status mix): ~2% of Pipes Planned, as
extensions at dead ends, and ~1% Abandoned old ACP, each beside its In Service replacement.
Both keep every In Service Pipe supplied and leave no Pipe crossing another."""

import random
from collections import Counter
from dataclasses import replace

from shapely import STRtree
from shapely.geometry import LineString, MultiPolygon

from pdam_generator.model import Network, Pipe

PLANNED_SHARE = 0.02
ABANDONED_SHARE = 0.01
ABANDONED_OFFSET_M = 1.5


def _degree(net: Network) -> Counter[int]:
    degree: Counter[int] = Counter()
    for pipe in net.pipes:
        degree[pipe.start] += 1
        degree[pipe.end] += 1
    return degree


def plan_extensions(net: Network, rng: random.Random) -> None:
    """Set ~2% of Pipes, each the last Pipe before a Tertiary/Pelayanan dead end, to Planned."""
    degree = _degree(net)
    candidates = [
        i
        for i, p in enumerate(net.pipes)
        if p.spec.distribution_order in ("Tertiary", "Pelayanan")
        and any(degree[e] == 1 and net.nodes[e].node_type == "Junction" for e in (p.start, p.end))
    ]
    count = min(len(candidates), round(PLANNED_SHARE * len(net.pipes)))
    for i in sorted(rng.sample(candidates, count)):
        pipe = net.pipes[i]
        pipe.spec = replace(pipe.spec, asset_status="Planned", installation_year=None)
        tip = pipe.end if degree[pipe.end] == 1 else pipe.start
        net.nodes[tip].asset_status = "Planned"
        net.nodes[tip].installation_year = None


def _beside(pipe: Pipe) -> LineString:
    """The old Pipe 1.5 m beside the new one, sharing its end Nodes."""
    offset = LineString(pipe.coords).offset_curve(ABANDONED_OFFSET_M)
    inner = [offset.interpolate(f, normalized=True) for f in (0.2, 0.5, 0.8)]
    return LineString(
        [pipe.coords[0], *((round(p.x, 3), round(p.y, 3)) for p in inner), pipe.coords[-1]]
    )


def _candidates(net: Network) -> list[int]:
    return [
        i
        for i, p in enumerate(net.pipes)
        if p.spec.asset_status == "In Service"
        and 100 <= p.spec.nominal_diameter_mm <= 250
        and LineString(p.coords).length >= 20.0
        and net.nodes[p.start].node_type == net.nodes[p.end].node_type == "Junction"
    ]


def abandon_and_replace(net: Network, zones: list[MultiPolygon], rng: random.Random) -> None:
    """For ~1% of Pipes: an Abandoned ACP Pipe left in the ground beside an In Service
    replacement (the existing Pipe, given a new material and a recent year). The old Pipe
    stays inside one Zone, so it never crosses a Zone boundary."""
    inside = [zone.buffer(0.01) for zone in zones]
    tree = STRtree([LineString(p.coords) for p in net.pipes])
    count = round(ABANDONED_SHARE * len(net.pipes))
    candidates = _candidates(net)
    rng.shuffle(candidates)
    added: list[LineString] = []
    for i in candidates:
        if len(added) == count:
            break
        old = _beside(net.pipes[i])
        crosses = len(tree.query(old, predicate="crosses")) or any(old.crosses(a) for a in added)
        if not crosses and any(zone.contains(old) for zone in inside):
            added.append(old)
            _replace(net, i, old, rng)


def _replace(net: Network, index: int, old: LineString, rng: random.Random) -> None:
    pipe = net.pipes[index]
    new = replace(
        pipe.spec, material=rng.choice(["PVC", "HDPE"]), installation_year=rng.randint(2010, 2024)
    )
    abandoned = replace(
        pipe.spec,
        material="ACP",
        asset_status="Abandoned",
        installation_year=rng.randint(1985, 1995),
    )
    pipe.spec = new
    net.pipes.append(Pipe(pipe.start, pipe.end, list(old.coords), abandoned))
