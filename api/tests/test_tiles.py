"""GET /tiles/{layer}/{z}/{x}/{y}.pbf serves network.tile_<layer> to every role."""

import pytest

from accounts.roles import Role
from tests.conftest import client_for

TILE_OVER_FIXTURE = "/tiles/zones/11/1630/1059.pbf"
TILE_ELSEWHERE = "/tiles/zones/11/0/0.pbf"
# The z16 tile holding the whole fixture network (db/fixtures/network.sql).
NETWORK_TILE = "/tiles/{layer}/16/52174/33896.pbf"


@pytest.mark.usefixtures("fixture_zones")
@pytest.mark.parametrize("role", list(Role))
def test_every_role_gets_the_zones_tile(role: Role) -> None:
    response = client_for(role).get(TILE_OVER_FIXTURE)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/vnd.mapbox-vector-tile"
    assert len(response.content) > 0


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("layer", ["pipes", "nodes", "customers"])
def test_every_role_gets_the_network_tiles(role: Role, layer: str) -> None:
    response = client_for(role).get(NETWORK_TILE.format(layer=layer))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/vnd.mapbox-vector-tile"
    assert len(response.content) > 0


@pytest.mark.usefixtures("fixture_zones")
def test_tile_elsewhere_is_empty() -> None:
    response = client_for(Role.VIEWER).get(TILE_ELSEWHERE)

    assert response.status_code == 200
    assert response.content == b""


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path", ["/tiles/valves/11/1630/1059.pbf", "/tiles/zones/2/4/0.pbf", "/tiles/zones/30/0/0.pbf"]
)
def test_unknown_layer_or_tile_is_404(path: str) -> None:
    assert client_for(Role.VIEWER).get(path).status_code == 404
