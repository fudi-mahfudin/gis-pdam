"""network.filter_options(): the filter fields per layer, with the options a client shows and
the tile code each option matches (slices.md § S14, ui.md § Filters)."""

from typing import Any

import psycopg
import pytest

from .network import scalar
from .test_tiles import FIXTURE_BBOX
from .tiles import features


def options(db: psycopg.Connection) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = scalar(db, "SELECT network.filter_options()")
    return result


def field(db: psycopg.Connection, layer: str, name: str) -> dict[str, Any]:
    (found,) = [f for f in options(db)[layer] if f["field"] == name]
    return found


def test_every_filter_layer_lists_its_fields_in_order(db: psycopg.Connection) -> None:
    layers = {layer: [f["field"] for f in fields] for layer, fields in options(db).items()}

    assert layers["pipes"] == [
        "pipe_class",
        "distribution_order",
        "material",
        "nominal_diameter",
        "installation_year",
        "asset_status",
        "zone",
    ]
    assert layers["valves"] == [
        "asset_status",
        "zone",
        "valve_kind",
        "normal_position",
        "operable",
    ]
    assert layers["customers"] == [
        "customer_status",
        "golongan_tarif",
        "kelompok",
        "meter_size",
        "zone",
    ]
    assert sorted(layers) == sorted(
        [
            "pipes",
            "valves",
            "junctions",
            "hydrants",
            "bulk_meters",
            "pumps",
            "reservoirs",
            "sources",
            "customers",
        ]
    )


def test_a_coded_field_offers_its_values_with_their_short_codes(db: psycopg.Connection) -> None:
    material = field(db, "pipes", "material")

    assert material["kind"] == "values"
    assert material["property"] == "mat"
    assert material["options"][-2:] == [
        {"value": "ACP", "code": "ACP"},
        {"value": "Unknown", "code": "UNK"},
    ]


def test_a_range_field_has_no_options(db: psycopg.Connection) -> None:
    year = field(db, "pipes", "installation_year")

    assert (year["kind"], year["property"], year["options"]) == ("range", "year", [])


@pytest.mark.usefixtures("fixture_zones")
def test_zone_offers_zone_codes_matching_the_zone_id_in_tiles(db: psycopg.Connection) -> None:
    zn01 = scalar(db, "SELECT id FROM network.zones WHERE code = 'ZN-01'")

    zone = field(db, "customers", "zone")

    assert zone["property"] == "zone"
    assert zone["options"][0] == {"value": "ZN-01", "code": zn01}


def test_golongan_tarif_and_operable_options(db: psycopg.Connection) -> None:
    golongan = field(db, "customers", "golongan_tarif")["options"]
    operable = field(db, "valves", "operable")["options"]

    assert golongan[:3] == [
        {"value": "S1", "code": "S1"},
        {"value": "S2", "code": "S2"},
        {"value": "R1", "code": "R1"},
    ]
    assert len(golongan) == 15
    assert operable == [{"value": True, "code": True}, {"value": False, "code": False}]


@pytest.mark.usefixtures("fixture_network")
@pytest.mark.parametrize(
    ("layer", "tile_layer"), [("pipes", "pipes"), ("valves", "nodes"), ("customers", "customers")]
)
def test_tiles_carry_the_property_of_every_filter_field(
    db: psycopg.Connection, layer: str, tile_layer: str
) -> None:
    carried = {key for f in features(db, tile_layer, FIXTURE_BBOX, 16) for key in f["properties"]}

    assert {f["property"] for f in options(db)[layer]} <= carried
