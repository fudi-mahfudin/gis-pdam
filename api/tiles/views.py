"""GET /tiles/{layer}/{z}/{x}/{y}.pbf: a vector tile from the layer's `db/` tile function.

There is no tile cache, so an edit shows on the next pan or zoom (docs/spec/architecture.md
§ Tiles and basemap).
"""

from django.db import connection
from django.http import Http404, HttpRequest, HttpResponse
from django.views.decorators.http import require_GET

from accounts.auth import require_role
from accounts.roles import ALL_ROLES

# Layer name in the URL → its `db/` function, `network.tile_<layer>(z, x, y)`.
TILE_FUNCTIONS = {
    layer: f"network.tile_{layer}" for layer in ("zones", "pipes", "nodes", "customers")
}

MAX_ZOOM = 24


@require_GET
@require_role(*ALL_ROLES)
def tile(request: HttpRequest, layer: str, z: int, x: int, y: int) -> HttpResponse:
    """The MVT for one tile (empty body where the layer has no features). Roles: all."""
    function = TILE_FUNCTIONS.get(layer)
    if function is None or z > MAX_ZOOM or x >= 2**z or y >= 2**z:
        raise Http404
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {function}(%s, %s, %s)", [z, x, y])
        row = cursor.fetchone()
    return HttpResponse(
        bytes(row[0]) if row else b"",
        content_type="application/vnd.mapbox-vector-tile",
        headers={"Cache-Control": "no-cache"},
    )
