"""Deliberate Validation Report findings that need a tee (dummy-data.md § deliberate
findings), seeded before the Pipes are split: a Service Pipe off the Transmission Pipe
(check 1), a Service Pipe crossing a Distribution Pipe with no Node (check 3), a Service
Pipe across a Zone boundary (check 6) and degree-2 Junctions between identical Pipes
(check 8). Each is placed where it causes no other finding, and each deliberate Service
Pipe gets one Customer.

The check codes are named in schema.md § Validation Report checks.
"""

import math
import random
from collections.abc import Iterator
from dataclasses import dataclass

from shapely.geometry import LineString, Point

from pdam_generator.layout import rounded
from pdam_generator.model import Customer, Finding, Network
from pdam_generator.service import END_SETBACK_M, Services
from pdam_generator.siting import Ground
from pdam_generator.zoning import ZoneLocator

STUB_M = 12.0
REACH_M = (5.0, 18.0)  # how far from the tee the crossing (Pipe or boundary) may lie
BEYOND_M = 6.0
POSITIONS = (0.5, 0.4, 0.6, 0.3, 0.7)
# The Transmission Pipe can run through excluded landuse for most of its length, so its
# whole length is tried, every few metres, middle first.
TRANSMISSION_STEP_M = 5.0
TEE_INSIDE_M = 1.0
ANGLES = (90.0, -90.0, 45.0, -45.0, 135.0, -135.0)
MERGEABLE_COUNT = 2
MERGEABLE_MIN_M = 60.0

Vector = tuple[float, float]


@dataclass(frozen=True)
class Stub:
    """A candidate Service Pipe: from `tee` on `parent`, heading off at a fixed angle."""

    parent: int
    tee: Point
    heading: Vector

    def at(self, metres: float) -> Point:
        return Point(self.tee.x + self.heading[0] * metres, self.tee.y + self.heading[1] * metres)

    def ray(self, metres: float) -> LineString:
        return LineString([self.tee, self.at(metres)])


class Seeder:
    def __init__(
        self,
        net: Network,
        services: Services,
        locator: ZoneLocator,
        ground: Ground,
        rng: random.Random,
    ) -> None:
        self.net, self.services, self.locator, self.rng = net, services, locator, rng
        self.ground = ground
        self.reserved: set[int] = set()  # Pipes a finding depends on: never split

    def _stubs(self, parent: int, fractions: tuple[float, ...] = POSITIONS) -> Iterator[Stub]:
        line = self.services.lines[parent]
        for fraction in fractions:
            tee = self.services.tee_point(parent, line.interpolate(line.length * fraction))
            if tee is None:
                return
            at = line.project(tee)
            a = line.interpolate(max(at - 0.5, 0.0))
            b = line.interpolate(min(at + 0.5, line.length))
            norm = math.hypot(b.x - a.x, b.y - a.y) or 1.0
            dx, dy = (b.x - a.x) / norm, (b.y - a.y) / norm
            for angle in ANGLES:
                c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
                yield Stub(parent, tee, (dx * c - dy * s, dx * s + dy * c))

    def _inside(self, segment: LineString) -> int | None:
        """The Zone holding the whole segment, if one does."""
        return next((i for i, p in enumerate(self.locator.polygons) if p.contains(segment)), None)

    def _build(
        self, stub: Stub, length: float, crossing: frozenset[int] = frozenset()
    ) -> int | None:
        """The Service Pipe of `stub`, `length` long, with its Customer beyond its end, where
        a frontage Customer could stand (no building, no excluded landuse)."""
        end = stub.at(length + END_SETBACK_M)
        if not self.ground.open(end) or not self.services.clear(stub.ray(length), crossing):
            return None
        zone = next((i for i, p in enumerate(self.locator.polygons) if p.contains(end)), None)
        pipe = self.services.add(stub.parent, stub.tee, stub.at(length), zone, self.rng)
        self.net.customers.append(Customer(rounded(end), zone, pipe))
        return pipe

    def _candidates(self) -> list[int]:
        pipes = [
            i
            for i, ok in enumerate(self.services.teeable)
            if ok and i not in self.services.tees and i not in self.reserved
        ]
        self.rng.shuffle(pipes)
        return pipes

    def _deep_inside(self, stub: Stub) -> bool:
        """Whether the tee lies TEE_INSIDE_M inside a Zone, so both pieces of the split
        Transmission Pipe keep some length in it (else one is a check 2 finding of its own)."""
        return any(p.buffer(-TEE_INSIDE_M).contains(stub.tee) for p in self.locator.polygons)

    def service_off_transmission(self) -> list[Finding]:
        """Check 1: a Service Pipe tapped off the Transmission Pipe inside the Zones."""
        for parent, pipe in enumerate(self.net.pipes):
            if pipe.spec.pipe_class != "Transmission":
                continue
            steps = max(int(self.services.lines[parent].length // TRANSMISSION_STEP_M), 1)
            fractions = sorted((i / steps for i in range(steps + 1)), key=lambda f: abs(f - 0.5))
            for stub in self._stubs(parent, tuple(fractions)):
                if self._inside(stub.ray(STUB_M + 2 * END_SETBACK_M)) is None:
                    continue
                if not self._deep_inside(stub):
                    continue
                made = self._build(stub, STUB_M)
                if made is not None:
                    note = "Service Pipe tapped directly off the Transmission Pipe"
                    return [Finding("PIPE_CLASS_ADJACENCY", "pipes", made, note)]
        return []

    def _crossed(self, stub: Stub) -> tuple[int, float] | None:
        """The one Distribution Pipe the stub's ray would cross, and how far out."""
        ray = stub.ray(REACH_M[1] + BEYOND_M)
        hits = [int(i) for i in self.services.tree.query(ray, predicate="intersects")]
        hits = [i for i in hits if i != stub.parent]
        if len(hits) != 1 or not self.services.teeable[hits[0]] or hits[0] in self.services.tees:
            return None
        other = self.services.lines[hits[0]]
        where = ray.intersection(other)
        if not isinstance(where, Point) or not REACH_M[0] <= stub.tee.distance(where) <= REACH_M[1]:
            return None
        if min(where.distance(Point(other.coords[i])) for i in (0, -1)) < 2.0:
            return None
        return hits[0], stub.tee.distance(where)

    def crossing(self) -> list[Finding]:
        """Check 3: a Service Pipe crossing a Distribution Pipe with no Node; both listed."""
        for parent in self._candidates():
            for stub in self._stubs(parent):
                crossed = self._crossed(stub)
                if crossed is None:
                    continue
                other, distance = crossed
                if self._inside(stub.ray(distance + BEYOND_M + 2 * END_SETBACK_M)) is None:
                    continue
                made = self._build(stub, distance + BEYOND_M, frozenset({other}))
                if made is not None:
                    self.reserved.add(other)
                    note = "Service Pipe crosses a Distribution Pipe with no Node"
                    return [Finding("PIPE_CROSSING", "pipes", i, note) for i in (made, other)]
        return []

    def _boundary(self, stub: Stub) -> float | None:
        """How far out the stub's ray leaves its Zone into another one, if it does cleanly."""
        cut = stub.ray(REACH_M[1]).intersection(self.locator.boundaries)
        if not isinstance(cut, Point) or stub.tee.distance(cut) < REACH_M[0]:
            return None
        distance = stub.tee.distance(cut)
        home = self._inside(stub.ray(distance - 0.5))
        far = LineString(
            [stub.at(distance + 0.5), stub.at(distance + BEYOND_M + 2 * END_SETBACK_M)]
        )
        other = self._inside(far)
        return distance if home is not None and other is not None and other != home else None

    def across_boundary(self) -> list[Finding]:
        """Check 6: a Service Pipe from one Zone into the next, with no Node at the boundary;
        its Customer stands in the other Zone."""
        for parent in self._candidates():
            for stub in self._stubs(parent):
                distance = self._boundary(stub)
                if distance is None:
                    continue
                made = self._build(stub, distance + BEYOND_M)
                if made is not None:
                    note = "Service Pipe crosses a Zone boundary with no Closed Valve or Bulk Meter"
                    return [Finding("OPEN_ZONE_BOUNDARY", "pipes", made, note)]
        return []

    def mergeable(self) -> list[Finding]:
        """Check 8: a Junction in the middle of a long Pipe, so both halves are identical."""
        found = []
        for parent in self._candidates():
            line = self.services.lines[parent]
            if line.length < MERGEABLE_MIN_M:
                continue
            node = self.services.tee_node(parent, Point(rounded(line.interpolate(line.length / 2))))
            self.reserved.add(parent)
            note = "Junction of degree 2 between two identical Pipes"
            found.append(Finding("MERGEABLE_JUNCTION", "nodes", node, note))
            if len(found) == MERGEABLE_COUNT:
                break
        return found


def seed_tees(
    net: Network, services: Services, locator: ZoneLocator, ground: Ground, rng: random.Random
) -> None:
    """Add the tee findings to `net` (and their tees to `services`) before the split."""
    seeder = Seeder(net, services, locator, ground, rng)
    net.findings += [
        *seeder.service_off_transmission(),
        *seeder.crossing(),
        *seeder.across_boundary(),
        *seeder.mergeable(),
    ]
