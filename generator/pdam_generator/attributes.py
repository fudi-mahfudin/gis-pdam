"""Seeded attribute rules for Pipes and Nodes (dummy-data.md § Pipes, § Valves)."""

import random

from pdam_generator.model import Node, PipeSpec

FIRST_YEAR, LAST_YEAR = 1985, 2024
_DIAMETERS = {
    "Primary": ([300, 350, 400], [4, 3, 3]),
    "Secondary": ([150, 200], [6, 4]),
    "Tertiary": ([100, 75], [85, 15]),
    "Pelayanan": ([50, 75], [6, 4]),
}
UNKNOWN_MATERIAL_SHARE = 0.03
INOPERABLE_SHARE = 0.05


def _material(diameter: int, year: int, rng: random.Random) -> str:
    if diameter >= 300:
        return rng.choices(["DCIP", "Steel"], [7, 3])[0]
    if diameter >= 100:
        if year <= 1995 and rng.random() < 0.5:
            return "ACP"
        return rng.choices(["PVC", "HDPE"], [8, 2])[0]
    if year <= 2000 and rng.random() < 0.4:
        return "GIP"
    return rng.choices(["PVC", "HDPE"], [65, 35])[0]


def distribution_spec(order: str, rng: random.Random) -> PipeSpec:
    """A Distribution Pipe of `order`: diameter by order, material by diameter and age."""
    sizes, weights = _DIAMETERS[order]
    diameter = rng.choices(sizes, weights)[0]
    year = rng.randint(FIRST_YEAR, LAST_YEAR)
    material = _material(diameter, year, rng)
    if rng.random() < UNKNOWN_MATERIAL_SHARE:
        material = "Unknown"
    return PipeSpec("Distribution", order, material, diameter, year)


def transmission_spec(rng: random.Random) -> PipeSpec:
    return PipeSpec("Transmission", None, "DCIP", rng.choice([600, 700]), rng.randint(2021, 2023))


def hydrant_stub_spec(parent: PipeSpec) -> PipeSpec:
    """Each Hydrant sits on its own 75 mm Pelayanan stub (dummy-data.md § Hydrants)."""
    return PipeSpec("Distribution", "Pelayanan", "PVC", 75, parent.installation_year)


def isolating_valve(spec: PipeSpec, rng: random.Random, closed: bool = False) -> Node:
    """A Gate (Butterfly from 300 mm) Valve; ~5% of them are inoperable."""
    kind = "Butterfly" if spec.nominal_diameter_mm >= 300 else "Gate"
    return valve(spec, kind, rng.random() >= INOPERABLE_SHARE, closed)


def valve(spec: PipeSpec, kind: str, operable: bool = True, closed: bool = False) -> Node:
    attrs: dict[str, object] = {
        "valve_kind": kind,
        "normal_position": "Closed" if closed else "Open",
        "operable": operable,
        "diameter_mm": spec.nominal_diameter_mm,
    }
    return Node("Valve", (0.0, 0.0), spec.installation_year, attrs=attrs)


def bulk_meter(spec: PipeSpec, metered_zone: str | None, rng: random.Random) -> Node:
    serial = f"BM{rng.randint(10**7, 10**8 - 1)}"
    attrs: dict[str, object] = {
        "diameter_mm": spec.nominal_diameter_mm,
        "serial": serial,
        "metered_zone": metered_zone,
    }
    return Node("Bulk Meter", (0.0, 0.0), spec.installation_year, attrs=attrs)


def pump(capacity_lps: float, head_m: float, year: int) -> Node:
    return Node("Pump", (0.0, 0.0), year, attrs={"capacity_lps": capacity_lps, "head_m": head_m})
