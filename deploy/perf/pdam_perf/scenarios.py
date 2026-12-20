"""The named scenarios: each returns its timings (seconds) for `clients` concurrent clients.

Karawaci targets: prd.md § Non-functional requirements (p95, 5 concurrent users).
"""

import random
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlencode

from pdam_perf import edits, moving, saving
from pdam_perf.client import Client
from pdam_perf.edits import Bbox
from pdam_perf.tiles import area_tiles, viewport_tiles

# Each vector source's minzoom (styles/network.json): a browser asks for no tile below it.
LAYER_MINZOOM = {"zones": 0, "pipes": 12, "nodes": 14, "customers": 15}
# The map's initial view (styles/network.json) in the map area of a 1366x768 screen (ui.md).
INITIAL_VIEW = (106.615, -6.1825, 13)
MAP_SIZE = (1366 - 330, 768 - 48)
# A browser opens about this many requests to the app at once.
BROWSER_CONNECTIONS = 6
# What users type into the search box (ui.md § Search): a Nomor Sambungan (its area prefix
# first), codes, a name, streets and Zones.
SEARCH_TERMS = [
    "-03-000123",
    "VLV-0001",
    "PIP-00020",
    "AM8607",
    "Santoso",
    "Jalan Anggrek",
    "Gang Mede",
    "Cimone",
    "ZN-05",
]
# The search dropdown asks from this many characters on (web/src/search/SearchBox.tsx).
SEARCH_MIN_CHARS = 3
# Rows in the search dropdown (ui.md § Search).
DROPDOWN_ROWS = 10


@dataclass(frozen=True)
class Dataset:
    """What the scenarios need to know of a dataset."""

    # The lon/lat bbox of its Zones (west, south, east, north): the tiles are drawn over it.
    bbox: Bbox
    # Where the edit scenarios find their Pipes: a Karawaci-sized part, so their untimed
    # setup (the Pipes of a strip) stays small at city scale.
    edit_bbox: Bbox
    # Tiles per client, drawn at random from every tile over `bbox` (None: all of them).
    tile_limit: int | None
    # The area part of Nomor Sambungan (generator/pdam_generator/areas.py).
    nomor_prefix: str


@dataclass(frozen=True)
class Run:
    """Where and as whom the scenarios run."""

    base_url: str
    username: str
    password: str
    clients: int
    dataset: Dataset

    def client(self) -> Client:
        client = Client(self.base_url)
        client.sign_in(self.username, self.password)
        return client


def tile_path(layer: str, z: int, x: int, y: int) -> str:
    return f"/tiles/{layer}/{z}/{x}/{y}.pbf"


def tile_sample(bbox: Bbox, limit: int | None = None) -> list[str]:
    """Every tile a browser could ask for over the area, z12-z16, for each layer; or a
    fixed random draw of `limit` of them (the city has about twelve times Karawaci's)."""
    every = [
        tile_path(layer, z, x, y)
        for z, x, y in area_tiles(bbox, [12, 13, 14, 15, 16])
        for layer, minzoom in LAYER_MINZOOM.items()
        if z >= minzoom
    ]
    return every if limit is None else random.Random(0).sample(every, limit)


def each_client(run: Run, work: Callable[[Client, int], list[float]]) -> list[float]:
    clients = [run.client() for _ in range(run.clients)]
    with ThreadPoolExecutor(run.clients) as pool:
        timings = pool.map(work, clients, range(run.clients))
    return [t for client_timings in timings for t in client_timings]


def tiles(run: Run) -> list[float]:
    """Every client fetches the whole tile sample, in its own shuffled order (uncached)."""
    sample = tile_sample(run.dataset.bbox, run.dataset.tile_limit)

    def work(client: Client, seed: int) -> list[float]:
        paths = random.Random(seed).sample(sample, len(sample))
        return [client.timed_get(path) for path in paths]

    return each_client(run, work)


def _assets(index_html: str) -> list[str]:
    return re.findall(r'(?:src|href)="(/assets/[^"]+)"', index_html)


def initial_map_load(run: Run) -> list[float]:
    """Each client opens the map cold: the page, its assets, the session and the first tiles.

    Basemap tiles come from the providers, not the stack, so they are left out (LAN target).
    """
    lon, lat, z = INITIAL_VIEW
    view = viewport_tiles(lon, lat, z, *MAP_SIZE)
    layers = [layer for layer, minzoom in LAYER_MINZOOM.items() if z >= minzoom]

    def work(client: Client, _: int) -> list[float]:
        started = time.perf_counter()
        index = client.get("/").decode()
        with ThreadPoolExecutor(BROWSER_CONNECTIONS) as pool:
            # As a browser does: the page's scripts and styles, then the app asks for the
            # session, then the map asks for the tiles of its view.
            list(pool.map(client.get, _assets(index)))
            client.get("/api/auth/me")
            list(pool.map(client.get, [tile_path(layer, *xyz) for xyz in view for layer in layers]))
        return [time.perf_counter() - started]

    return each_client(run, work)


def keystrokes(term: str) -> list[str]:
    """Each text the box holds while `term` is typed, from the first one the dropdown sends."""
    return [term[:n] for n in range(SEARCH_MIN_CHARS, len(term) + 1)]


def search_as_you_type(run: Run) -> list[float]:
    """Every client types every term; each keystroke asks for the dropdown (no debounce, so
    this is a worst case)."""
    terms = [run.dataset.nomor_prefix + SEARCH_TERMS[0], *SEARCH_TERMS[1:]]
    paths = [
        "/api/search?" + urlencode({"q": text, "limit": DROPDOWN_ROWS})
        for term in terms
        for text in keystrokes(term)
    ]

    def work(client: Client, seed: int) -> list[float]:
        return [client.timed_get(path) for path in random.Random(seed).sample(paths, len(paths))]

    return each_client(run, work)


# Runs of the report per client: enough for a p95 over 5 clients.
REPORT_RUNS = 10


def zone_summary(run: Run) -> list[float]:
    """Each client runs the Zone Summary over the whole network, unfiltered, again and again."""

    def work(client: Client, _: int) -> list[float]:
        return [client.timed_get("/api/reports/zone_summary") for _ in range(REPORT_RUNS)]

    return each_client(run, work)


def edit_round_trip(run: Run) -> list[float]:
    """Place Valve and Draw Pipe into a Pipe, each until its change set has arrived (S7)."""
    return edits.edits([run.client() for _ in range(run.clients)], run.dataset.edit_bbox)


def save_and_delete_round_trip(run: Run) -> list[float]:
    """Save a Pipe (PATCH) and delete a Valve with a merge, each until its change set (S8)."""
    clients = [run.client() for _ in range(run.clients)]
    return saving.saves_and_deletes(clients, run.dataset.edit_bbox)


def move_to_nearest_round_trip(run: Run) -> list[float]:
    """Move a Pipe's Customers (at most 20) to the nearest Pipe and abandon it (S9)."""
    return moving.moves([run.client() for _ in range(run.clients)], run.dataset.edit_bbox)
