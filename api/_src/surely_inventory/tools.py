"""Fixture IO and fault injectors (sold-out nights, closed cities, removed flights).

All injectors are functional: they return a new Inventory and never mutate the input.
Run `python -m surely_inventory.tools generate` to (re)write the default fixture.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from surely_models import Inventory

from surely_inventory.generator import DEFAULT_SEED, generate

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures"
DEFAULT_FIXTURE = FIXTURE_DIR / f"synthetic_{DEFAULT_SEED}.json"


def save(inv: Inventory, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(inv.model_dump_json(), encoding="utf-8")


def load(path: Path) -> Inventory:
    return Inventory.model_validate_json(path.read_text(encoding="utf-8"))


def load_default() -> Inventory:
    """Load the checked-in default fixture, generating it first if it is missing."""
    if not DEFAULT_FIXTURE.exists():
        save(generate(), DEFAULT_FIXTURE)
    return load(DEFAULT_FIXTURE)


def with_sold_out(inv: Inventory, city: str, dates: Iterable[date]) -> Inventory:
    iso = {d.isoformat() for d in dates}
    hotels = [
        h.model_copy(update={"rooms": {d: (0 if d in iso else n) for d, n in h.rooms.items()}})
        if h.city == city else h
        for h in inv.hotels
    ]
    return inv.model_copy(update={"hotels": hotels})


def with_city_closed(inv: Inventory, city: str, dates: Iterable[date]) -> Inventory:
    """City closure: no rooms, and no flight may arrive there, on the given dates."""
    closed = set(dates)
    out = with_sold_out(inv, city, closed)
    flights = [f for f in out.flights if not (f.dest == city and f.arr_local.date() in closed)]
    return out.model_copy(update={"flights": flights})


def without_flights(inv: Inventory, flight_ids: Iterable[str]) -> Inventory:
    gone = set(flight_ids)
    return inv.model_copy(update={"flights": [f for f in inv.flights if f.id not in gone]})


def without_hotels(inv: Inventory, hotel_ids: Iterable[str]) -> Inventory:
    gone = set(hotel_ids)
    return inv.model_copy(update={"hotels": [h for h in inv.hotels if h.id not in gone]})


if __name__ == "__main__":
    if sys.argv[1:] == ["generate"]:
        save(generate(), DEFAULT_FIXTURE)
        print(f"wrote {DEFAULT_FIXTURE}")
    else:
        sys.exit("usage: python -m surely_inventory.tools generate")
