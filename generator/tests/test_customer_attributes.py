"""Acceptance: Golongan Tarif and Customer Status shares within ±2 points of the targets;
the meter, date and code rules of dummy-data.md § Customers."""

import re
from collections import Counter
from pathlib import Path

import pytest

from tests.gpkg_reader import read_layer

# dummy-data.md § Customers, in percent; N1-N4 and S1/S2 are targets for the group.
GOLONGAN_TARGETS = {
    ("R2",): 45.0,
    ("R3",): 25.0,
    ("R4",): 8.0,
    ("R1",): 5.0,
    ("R5",): 2.0,
    ("N1", "N2", "N3", "N4"): 8.0,
    ("S1", "S2"): 2.0,
    ("IP",): 1.5,
    ("BSH",): 1.0,
    ("IND",): 0.5,
    ("K",): 0.0,
}
STATUS_TARGETS = {"Active": 88.0, "Temporarily Closed": 7.0, "Disconnected": 5.0}
METER_SIZES = {'½"', '¾"', '1"', '1½"', '2"'}


def percent(counts: Counter[str], keys: tuple[str, ...], total: int) -> float:
    return 100 * sum(counts[k] for k in keys) / total


@pytest.mark.parametrize(("codes", "target"), GOLONGAN_TARGETS.items())
def test_golongan_tarif_shares_are_within_two_points(
    gpkg: Path, codes: tuple[str, ...], target: float
) -> None:
    customers = read_layer(gpkg, "customers")
    counts = Counter(c["golongan_tarif"] for c in customers)
    assert percent(counts, codes, len(customers)) == pytest.approx(target, abs=2.0)


@pytest.mark.parametrize(("status", "target"), STATUS_TARGETS.items())
def test_customer_status_shares_are_within_two_points(
    gpkg: Path, status: str, target: float
) -> None:
    customers = read_layer(gpkg, "customers")
    counts = Counter(c["customer_status"] for c in customers)
    assert percent(counts, (status,), len(customers)) == pytest.approx(target, abs=2.0)


def test_karawaci_has_a_handful_of_k_and_business_codes_lean_to_the_big_roads(
    karawaci_gpkg: Path,
) -> None:
    customers = read_layer(karawaci_gpkg, "customers")
    pipes = {p["asset_code"]: p for p in read_layer(karawaci_gpkg, "pipes")}
    k = sum(c["golongan_tarif"] == "K" for c in customers)
    assert 1 <= k <= 10

    def big_road_share(codes: set[str]) -> float:
        group = [c for c in customers if c["golongan_tarif"] in codes]
        big = [
            c for c in group if pipes[c["pipe"]]["distribution_order"] in ("Primary", "Secondary")
        ]
        return len(big) / len(group)

    assert big_road_share({"N1", "N2", "N3", "N4", "IND", "IP"}) > 1.5 * big_road_share(
        {"R2", "R3"}
    )


def test_meters_and_connection_dates(gpkg: Path) -> None:
    customers = read_layer(gpkg, "customers")
    for c in customers:
        connected = int(c["connection_date"][:4])
        assert 1990 <= connected <= 2024
        assert c["meter_installation_year"] >= connected, c["nomor_sambungan"]
        assert c["meter_size"] in METER_SIZES
        if c["meter_size"] != '½"':
            assert c["golongan_tarif"] in ("N1", "N2", "N3", "N4", "IND", "IP")
        assert c["meter_serial"]
        assert c["meter_brand"]
    half_inch = sum(c["meter_size"] == '½"' for c in customers) / len(customers)
    overdue = sum(c["meter_installation_year"] < 2021 for c in customers) / len(customers)
    assert 0.92 <= half_inch <= 0.98
    assert 0.22 <= overdue <= 0.38


def test_nomor_sambungan_is_unique_and_names_the_zone(gpkg: Path) -> None:
    customers = read_layer(gpkg, "customers")
    zones = read_layer(gpkg, "zones")
    numbers = [c["nomor_sambungan"] for c in customers]
    assert len(set(numbers)) == len(numbers)
    for c in customers:
        match = re.fullmatch(r"[A-Z]{3}-(\d{2})-\d{6}", c["nomor_sambungan"])
        assert match, c["nomor_sambungan"]
        zone = next((z for z in zones if z["geom"].contains(c["geom"])), None)
        if zone is not None:
            assert zone["code"] == f"ZN-{match.group(1)}"
            assert c["address"].endswith(f", {zone['name']}")


def test_names_and_addresses_are_filled(gpkg: Path) -> None:
    for c in read_layer(gpkg, "customers"):
        assert c["name"]
        assert re.search(r" No\. \d+, RT \d{3}/RW \d{3}, ", c["address"]), c["address"]
