"""Customers on the network (dummy-data.md § Customers): each kelurahan filled to its quota
from its sites, every Customer connected to a Distribution Pipe within 25 m or to a shared
Service Pipe.

Order matters: the far Customers are connected first (farthest first, so one long Service
Pipe gathers the Customers along it), Pipes are split at the tees, and only then are the
near Customers put on the nearest piece. A site that cannot be connected is skipped and the
kelurahan takes its next site instead.
"""

import random
from dataclasses import replace

from shapely import STRtree
from shapely.geometry import LineString, Point

from pdam_generator import siting
from pdam_generator.model import Customer, Network
from pdam_generator.osm import Extract
from pdam_generator.service import DIRECT_M, MAX_SERVICE_M, Services, eligible

# Service Pipe Nominal Diameter by the number of Customers it serves.
SERVICE_DIAMETERS = ((2, 25), (5, 32), (10, 40))
SERVICE_DIAMETER_MAX = 50


class _Filling:
    def __init__(self, net: Network, extract: Extract, rng: random.Random) -> None:
        self.services = Services(net)
        self.polygons = [k.polygon for k in extract.kelurahan]
        self.sites = siting.sites(extract, rng)
        self.cursor = [0] * len(self.sites)
        self.rng = rng

    def next_site(self, zone: int, far_ok: bool) -> tuple[Customer, float] | None:
        """The zone's next usable site as a Customer, with its distance to the network."""
        while self.cursor[zone] < len(self.sites[zone]):
            site = self.sites[zone][self.cursor[zone]]
            self.cursor[zone] += 1
            point = Point(site.xy)
            if self.services.direct_distance(point) <= DIRECT_M:
                return Customer(site.xy, zone), 0.0
            distance = self.services.nearest(point)[1]
            if far_ok and distance <= MAX_SERVICE_M:
                return Customer(site.xy, zone), distance
        return None

    def connect_far(self, customer: Customer) -> bool:
        point = Point(customer.xy)
        assert customer.zone is not None
        pipe = self.services.join(point, customer.zone)
        if pipe is None:
            polygon = self.polygons[customer.zone]
            pipe = self.services.toward(point, customer.zone, polygon, self.rng)
        if pipe is None:
            return False
        customer.pipe = pipe
        return True


def connect(net: Network, extract: Extract, total: int, rng: random.Random) -> Services:
    """Add the Customers to `net`; the far ones get their Service Pipes and tees now, the
    near ones keep `pipe = -1` until `attach_direct` runs after the split."""
    quota = siting.quotas(extract, total, rng)
    filling = _Filling(net, extract, rng)
    near: list[Customer] = []
    far: list[tuple[float, Customer]] = []
    for zone, wanted in enumerate(quota):
        for _ in range(wanted):
            found = filling.next_site(zone, far_ok=True)
            if found is None:
                break
            customer, distance = found
            (far.append((distance, customer)) if distance else near.append(customer))
    short = [0] * len(quota)
    for _, customer in sorted(far, key=lambda f: (-f[0], f[1].xy)):
        if not filling.connect_far(customer):
            assert customer.zone is not None
            short[customer.zone] += 1
    for zone, missing in enumerate(short):
        for _ in range(missing):
            found = filling.next_site(zone, far_ok=False)
            if found is not None:
                near.append(found[0])
    connected = [c for _, c in far if c.pipe >= 0]
    net.customers = sorted([*near, *connected], key=lambda c: (c.zone, -c.xy[1], c.xy[0]))
    return filling.services


def attach_direct(net: Network) -> None:
    """Put every Customer not yet on a Pipe on the nearest In Service Distribution Pipe."""
    pipes = [i for i in range(len(net.pipes)) if eligible(net, i)]
    lines = [LineString(net.pipes[i].coords) for i in pipes]
    tree = STRtree(lines)
    for customer in net.customers:
        if customer.pipe < 0:
            point = Point(customer.xy)
            hits = tree.query_nearest(point, all_matches=True)
            customer.pipe = pipes[min(int(i) for i in hits)]


def size_service_pipes(net: Network) -> None:
    """Nominal Diameter 25–50 mm by the number of Customers a Service Pipe serves."""
    served = [0] * len(net.pipes)
    for customer in net.customers:
        served[customer.pipe] += 1
    for i, pipe in enumerate(net.pipes):
        if pipe.spec.pipe_class == "Service":
            size = next((d for n, d in SERVICE_DIAMETERS if served[i] <= n), SERVICE_DIAMETER_MAX)
            pipe.spec = replace(pipe.spec, nominal_diameter_mm=size)
