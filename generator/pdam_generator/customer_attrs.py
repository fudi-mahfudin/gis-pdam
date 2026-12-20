"""Customer attributes (dummy-data.md § Customers, § Codes): Golongan Tarif, Customer
Status, meter, Connection Date, names, addresses and Nomor Sambungan.

Shares are exact counts (largest remainder), so they hit their targets on any area size.
The Golongan Tarif targets in the spec add up to 98% plus a handful of K; they are scaled
to the whole, which keeps each within a fraction of a point of its target.
"""

import datetime
import math
import random
from collections.abc import Sequence

from faker import Faker
from shapely import STRtree
from shapely.geometry import Point

from pdam_generator.model import Network
from pdam_generator.osm import Extract, Road

GOLONGAN_SHARES = {
    "R2": 45.0, "R3": 25.0, "R4": 8.0, "R1": 5.0, "R5": 2.0,
    "N1": 3.0, "N2": 2.5, "N3": 1.5, "N4": 1.0, "S1": 1.2, "S2": 0.8,
    "IP": 1.5, "BSH": 1.0, "IND": 0.5,
}  # fmt: skip
K_PER_CUSTOMER = 0.0003  # "a handful": 5 in Karawaci
# Golongan biased toward trunk/primary/secondary frontage, and the bias factor.
BIG_ROAD_CODES = ("N1", "N2", "N3", "N4", "IND", "IP")
BIG_ROAD_BIAS = 4.0
BUSINESS_CODES = (*BIG_ROAD_CODES, "BSH")
STATUS_SHARES = {"Active": 88.0, "Temporarily Closed": 7.0, "Disconnected": 5.0}
LARGER_METERS = (['¾"', '1"', '1½"', '2"'], [50, 30, 12, 8])
LARGER_METER_SHARE = 0.5
METER_BRANDS = ["Itron", "Sensus", "Actaris", "Linflow", "Barindo", "Amico"]
FIRST_CONNECTION, LAST_CONNECTION = datetime.date(1990, 1, 1), datetime.date(2024, 12, 31)
# Meters older than five years at the snapshot are overdue for tera ulang; ~30% of them.
OVERDUE_SHARE = 0.30
ADDRESS_SEARCH_M = 80.0


def exact_counts(shares: dict[str, float], total: int) -> list[str]:
    """`total` labels in proportion to `shares`, rounded by largest remainder."""
    exact = {k: total * v / sum(shares.values()) for k, v in shares.items()}
    counts = {k: math.floor(x) for k, x in exact.items()}
    for k in sorted(exact, key=lambda k: (counts[k] - exact[k], k))[: total - sum(counts.values())]:
        counts[k] += 1
    return [k for k in shares for _ in range(counts[k])]


def _golongan(big_road: Sequence[bool], rng: random.Random) -> list[str]:
    handful = max(1, round(K_PER_CUSTOMER * len(big_road)))
    labels = exact_counts(GOLONGAN_SHARES, len(big_road) - handful) + ["K"] * handful
    biased = [c for c in labels if c in BIG_ROAD_CODES]
    rest = [c for c in labels if c not in BIG_ROAD_CODES]
    rng.shuffle(biased)
    rng.shuffle(rest)
    keys = [rng.random() * (BIG_ROAD_BIAS if big else 1.0) for big in big_road]
    order = sorted(range(len(big_road)), key=lambda i: (-keys[i], i))
    result = [""] * len(big_road)
    for i, code in zip(order, biased + rest, strict=True):
        result[i] = code
    return result


def _meter(
    code: str, connected: datetime.date, snapshot_year: int, rng: random.Random
) -> dict[str, object]:
    size = '½"'
    if code in BIG_ROAD_CODES and rng.random() < LARGER_METER_SHARE:
        size = rng.choices(*LARGER_METERS)[0]
    overdue_before = snapshot_year - 5
    may_be_overdue = connected.year < overdue_before
    # Scaled up because only the Customers connected early enough can have an old meter.
    early = (overdue_before - FIRST_CONNECTION.year) / (
        LAST_CONNECTION.year + 1 - FIRST_CONNECTION.year
    )
    if may_be_overdue and rng.random() < OVERDUE_SHARE / early:
        year = rng.randint(connected.year, overdue_before - 1)
    else:
        year = rng.randint(max(connected.year, overdue_before), snapshot_year - 1)
    brand = rng.choice(METER_BRANDS)
    serial = f"{brand[:2].upper()}{rng.randint(10**7, 10**8 - 1)}"
    return {"meter_size": size, "meter_brand": brand, "meter_serial": serial,
            "meter_installation_year": year}  # fmt: skip


class _Addresses:
    """Street name + number + RT/RW + kelurahan; unnamed roads get a synthetic Gang name."""

    def __init__(self, extract: Extract, fake: Faker) -> None:
        self.roads: list[Road] = [*extract.roads, *extract.service_roads]
        self.tree = STRtree([r.line for r in self.roads])
        self.gang: dict[int, str] = {}
        self.fake = fake

    def street(self, point: Point) -> str:
        hits = self.tree.query_nearest(point, max_distance=ADDRESS_SEARCH_M, all_matches=False)
        if not len(hits):
            return f"Gg. {self.fake.last_name()}"
        road = int(hits[0])
        name = self.roads[road].name
        if name is None:
            name = self.gang.setdefault(road, f"Gg. {self.fake.last_name()}")
        return name

    def address(self, point: Point, kelurahan: str, rng: random.Random) -> str:
        rw = 1 + (int(point.x // 400) + 3 * int(point.y // 400)) % 12
        rt = 1 + (int(point.x // 100) + 7 * int(point.y // 100)) % 15
        number = rng.randint(1, 150)
        return f"{self.street(point)} No. {number}, RT {rt:03d}/RW {rw:03d}, {kelurahan}"


def _big_road(net: Network) -> list[bool]:
    """Whether each Customer fronts a Primary or Secondary main (via its Service Pipe's tee)."""
    orders: dict[int, set[str | None]] = {}
    for pipe in net.pipes:
        for node in (pipe.start, pipe.end):
            orders.setdefault(node, set()).add(pipe.spec.distribution_order)
    big = {"Primary", "Secondary"}
    result = []
    for customer in net.customers:
        pipe = net.pipes[customer.pipe]
        found = (
            orders[pipe.start]
            if pipe.spec.pipe_class == "Service"
            else {pipe.spec.distribution_order}
        )
        result.append(bool(found & big))
    return result


def assign(
    net: Network,
    extract: Extract,
    zone_of: Sequence[int],
    snapshot_year: int,
    prefix: str,
    rng: random.Random,
) -> None:
    """Every attribute of every Customer; `zone_of` is each Customer's Zone, or the nearest
    one for a Customer outside every Zone (it names the kelurahan and the Nomor Sambungan)."""
    fake = Faker("id_ID")
    fake.seed_instance(rng.getrandbits(32))
    addresses = _Addresses(extract, fake)
    golongan = _golongan(_big_road(net), rng)
    status = exact_counts(STATUS_SHARES, len(net.customers))
    rng.shuffle(status)
    numbers = [0] * len(extract.kelurahan)
    span = (LAST_CONNECTION - FIRST_CONNECTION).days
    for i, customer in enumerate(net.customers):
        zone = zone_of[i]
        numbers[zone] += 1
        connected = FIRST_CONNECTION + datetime.timedelta(days=rng.randint(0, span))
        business = golongan[i] in BUSINESS_CODES
        customer.attrs = {
            "nomor_sambungan": f"{prefix}-{zone + 1:02d}-{numbers[zone]:06d}",
            "name": fake.company() if business else f"{fake.first_name()} {fake.last_name()}",
            "address": addresses.address(Point(customer.xy), extract.kelurahan[zone].name, rng),
            "golongan_tarif": golongan[i],
            "customer_status": status[i],
            "connection_date": connected.isoformat(),
            **_meter(golongan[i], connected, snapshot_year, rng),
        }
