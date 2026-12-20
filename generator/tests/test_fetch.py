"""`just fetch-osm`: the Overpass queries of each area (dummy-data.md § Generator).

Karawaci's queries made the published, pinned extract, so they must not change. The city
scale (`--area kota-tangerang`, S17) is never published or pinned: every query is undated
and bounded by a box small enough for the public mirrors."""

import re

from pdam_generator.areas import AREAS, KARAWACI
from pdam_generator.fetch import is_dated, query, selections

CITY = AREAS["kota-tangerang"]
_BOX = re.compile(r"\((-?[\d.]+),(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\)")


def _boxes(statements: list[str]) -> list[tuple[float, ...]]:
    return [tuple(float(v) for v in m.groups()) for s in statements for m in _BOX.finditer(s)]


def test_karawaci_network_is_one_dated_query_for_admin_levels_6_and_7() -> None:
    (network,) = selections(KARAWACI, 0)
    assert '"admin_level"~"^(6|7)$"' in network
    assert is_dated(KARAWACI, 0)
    assert '[date:"2026-12-20T00:00:00Z"]' in query(KARAWACI, network)


def test_karawaci_context_is_seven_undated_selections_by_quarter() -> None:
    assert not is_dated(KARAWACI, 1)
    assert len(selections(KARAWACI, 1)) == 7 * 4


def test_the_city_is_the_kota_tangerang_relation_and_its_kelurahan() -> None:
    assert CITY.kecamatan_relation == 7641583  # Kota Tangerang, admin_level 5
    assert all('"admin_level"~"^(5|6|7)$"' in s for s in selections(CITY, 0))


def test_every_city_query_is_bounded_by_a_box_of_at_most_a_sixteenth_of_the_city() -> None:
    s, w, n, e = -6.260, 106.548, -6.095, 106.752  # the city bbox (fetch.py)
    city_area = (n - s) * (e - w)
    for part in (0, 1):
        statements = selections(CITY, part)
        assert all(_BOX.search(st) for st in statements)
        for bs, bw, bn, be in _boxes(statements):
            assert (bn - bs) * (be - bw) <= city_area / 16 * 1.01  # boxes are rounded to 4 decimals


def test_city_queries_are_undated() -> None:
    assert not is_dated(CITY, 0)
    assert not is_dated(CITY, 1)


def test_city_context_is_one_union_of_every_context_selection_per_box() -> None:
    statements = selections(CITY, 1)
    assert len(statements) == 16
    assert all(len(set(_BOX.findall(s))) == 1 and len(_BOX.findall(s)) == 7 for s in statements)
