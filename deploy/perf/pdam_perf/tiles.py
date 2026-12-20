"""Web Mercator tile numbers: the tiles a map view needs, and the tiles over an area."""

import math

# MapLibre's vector tile size: at it, a map at zoom z draws the tiles of zoom z.
TILE_SIZE = 512


def _world_xy(lon: float, lat: float, z: int) -> tuple[float, float]:
    """lon/lat as world pixel coordinates at zoom z."""
    size = TILE_SIZE * 2**z
    x = (lon + 180) / 360 * size
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size
    return x, y


def _tile_range(low: float, high: float, z: int) -> range:
    """The tile numbers covering world pixels [low, high), clamped to the world."""
    last = 2**z - 1
    first = min(max(math.floor(low / TILE_SIZE), 0), last)
    end = min(max(math.ceil(high / TILE_SIZE) - 1, 0), last)
    return range(first, end + 1)


def viewport_tiles(
    lon: float, lat: float, z: int, width: int, height: int
) -> list[tuple[int, int, int]]:
    """The z/x/y tiles a width x height px view centred on lon/lat at zoom z draws."""
    cx, cy = _world_xy(lon, lat, z)
    xs = _tile_range(cx - width / 2, cx + width / 2, z)
    ys = _tile_range(cy - height / 2, cy + height / 2, z)
    return [(z, x, y) for x in xs for y in ys]


def area_tiles(
    bbox: tuple[float, float, float, float], zooms: list[int]
) -> list[tuple[int, int, int]]:
    """Every z/x/y tile over the lon/lat bbox (west, south, east, north) at each zoom."""
    west, south, east, north = bbox
    tiles = []
    for z in zooms:
        x0, y0 = _world_xy(west, north, z)
        x1, y1 = _world_xy(east, south, z)
        tiles += [(z, x, y) for x in _tile_range(x0, x1, z) for y in _tile_range(y0, y1, z)]
    return tiles
