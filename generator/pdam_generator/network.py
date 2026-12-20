"""Assemble the network: roads → chains → Zone crossings → Nodes → Pipes."""

import random
from collections import defaultdict

from shapely.geometry import LineString, Point

from pdam_generator import attributes as attr
from pdam_generator import placement, roads
from pdam_generator.layers import zone_code
from pdam_generator.layout import StubSite, accept, lay_chain
from pdam_generator.model import Network, Node, Pipe, PipeSpec
from pdam_generator.osm import Extract
from pdam_generator.placement import HYDRANT, Candidate, Plan
from pdam_generator.roads import Coord
from pdam_generator.supply import distances, open_crossings, site_feed
from pdam_generator.zoning import ZoneLocator, Zoning, zone_network

SOURCE_NAME, SOURCE_CAPACITY_LPS = "IPA Sitanala", 500.0
RESERVOIR_CAPACITY_M3 = 5000.0


def _boundary_nodes(
    plan: Plan, zoning: Zoning, opened: dict[int, int | None], rng: random.Random
) -> dict[int, list[Candidate]]:
    """A Bulk Meter on every open crossing, a Closed isolating Valve on every other one."""
    found: dict[int, list[Candidate]] = defaultdict(list)
    for i, crossing in enumerate(zoning.crossings):
        spec = plan.specs[crossing.chain]
        if i in opened:
            zone = opened[i]
            node = attr.bulk_meter(spec, None if zone is None else zone_code(zone), rng)
        else:
            node = attr.isolating_valve(spec, rng, closed=True)
        found[crossing.chain].append(Candidate(crossing.position, 0, 0.2, node))
    return found


def _candidates(
    plan: Plan, zoning: Zoning, opened: dict[int, int | None], rng: random.Random
) -> dict[int, list[Candidate]]:
    reservoir_zone = zone_code(zoning.unit_zone[zoning.vertex_unit[plan.reservoir]])
    rules = [
        _boundary_nodes(plan, zoning, opened, rng),
        {plan.main: placement.main_line(plan, reservoir_zone, rng)},
        placement.booster_and_prv(plan),
        placement.tee_valves(plan, rng),
        placement.washouts(plan, rng),
        placement.extra_valves(plan, rng),
        placement.air_releases(plan),
        placement.hydrants(plan),
    ]
    merged: dict[int, list[Candidate]] = defaultdict(list)
    for rule in rules:
        for chain, found in rule.items():
            merged[chain] += found
    return merged


def _plan(
    extract: Extract, locator: ZoneLocator, source: tuple[float, float], rng: random.Random
) -> tuple[Plan, Coord]:
    """The chains with their attributes, and where the Transmission Pipe enters the Zones."""
    pieces = roads.largest_component(roads.noded_pieces(extract))
    feed = site_feed(pieces, locator, source)
    pieces.append(roads.Piece("Primary", (feed.reservoir, feed.attach)))
    chains = roads.chains(pieces, {feed.attach})
    main = next(i for i, c in enumerate(chains) if feed.reservoir in (c.start, c.end))
    specs = [attr.distribution_spec(c.order, rng) for c in chains]
    specs[main] = PipeSpec("Distribution", "Primary", "DCIP", 400, 2023)
    return Plan(
        chains, specs, main, feed.reservoir, distances(chains, feed.reservoir)
    ), feed.boundary


def build_network(extract: Extract, source: tuple[float, float], rng: random.Random) -> Network:
    """The whole network for `extract`, fed from a Source at `source` (EPSG:32748)."""
    locator = ZoneLocator(extract.kelurahan)
    if any(p.intersects(Point(source)) for p in locator.polygons):
        raise ValueError("the Source must lie outside every Zone")
    plan, entry = _plan(extract, locator, source, rng)
    zoning = zone_network(plan.chains, locator)
    opened = open_crossings(plan.chains, zoning, zoning.vertex_unit[plan.reservoir], plan.dist)
    candidates = _candidates(plan, zoning, opened, rng)
    net = Network()
    source_node = net.add_node(
        Node(
            "Source", source, 2023, attrs={"name": SOURCE_NAME, "capacity_lps": SOURCE_CAPACITY_LPS}
        )
    )
    vertex = {
        plan.reservoir: net.add_node(
            Node(
                "Reservoir",
                plan.reservoir,
                2023,
                attrs={"capacity_m3": RESERVOIR_CAPACITY_M3, "reservoir_type": "Ground"},
            )
        )
    }
    for chain in plan.chains:
        for end in sorted((chain.start, chain.end)):
            if end not in vertex:
                vertex[end] = net.add_node(Node("Junction", end))
    _transmission(net, source_node, entry, vertex[plan.reservoir], rng)
    _lay_chains(net, plan, candidates, vertex, StubSite(plan.chains, locator), rng)
    return net


def _lay_chains(
    net: Network,
    plan: Plan,
    candidates: dict[int, list[Candidate]],
    vertex: dict[Coord, int],
    stubs: StubSite,
    rng: random.Random,
) -> None:
    for i, chain in enumerate(plan.chains):

        def fits(c: Candidate, line: LineString = chain.line) -> bool:
            return c.node != HYDRANT or stubs.hydrant(line, c.position) is not None

        kept = accept(chain.line.length, candidates.get(i, []), fits)
        if chain.start == chain.end and not kept:
            # A loop from one tee back to itself needs a Node, or its Pipe would start and
            # end on the same Node.
            loop_valve = attr.isolating_valve(plan.specs[i], rng)
            kept = [Candidate(chain.line.length / 2, 3, 1.0, loop_valve)]
        lay_chain(net, chain, plan.specs[i], kept, (vertex[chain.start], vertex[chain.end]), stubs)


def _transmission(
    net: Network, source: int, entry: tuple[float, float], reservoir: int, rng: random.Random
) -> None:
    """Source → Transmission → a Bulk Meter where it enters the Zones → the Reservoir."""
    spec = attr.transmission_spec(rng)
    meter = attr.bulk_meter(spec, None, rng)
    meter.xy = entry
    at = net.add_node(meter)
    net.pipes.append(Pipe(source, at, [net.nodes[source].xy, entry], spec))
    net.pipes.append(Pipe(at, reservoir, [entry, net.nodes[reservoir].xy], spec))
