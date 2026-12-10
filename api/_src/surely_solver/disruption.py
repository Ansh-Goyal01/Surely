"""Disruption events and their effect on inventory and on a booked itinerary."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from surely_inventory.tools import with_city_closed, without_flights, without_hotels
from surely_models import Frozen, Inventory, Itinerary

from surely_solver.catalog import Catalog


class Disruption(Frozen):
    kind: Literal["flight_cancelled", "city_closed", "hotel_overbooked", "supplier_failure"]
    at: date  # when the disruption is detected ("now" for penalty evaluation)
    flight_ids: list[str] = []
    hotel_ids: list[str] = []
    city: str | None = None
    start: date | None = None  # city_closed: first closed day
    end: date | None = None  # city_closed: last closed day
    note: str = ""


def closed_days(d: Disruption) -> list[date]:
    if d.start is None or d.end is None:
        return []
    return [d.start + timedelta(i) for i in range((d.end - d.start).days + 1)]


def apply_disruption(inv: Inventory, d: Disruption) -> Inventory:
    """The inventory as it looks after the disruption (a new object; the input is untouched)."""
    if d.kind == "city_closed":
        assert d.city is not None
        return with_city_closed(inv, d.city, closed_days(d))
    if d.kind == "hotel_overbooked":
        gone = set(d.hotel_ids)
        hotels = [h.model_copy(update={"rooms": {k: 0 for k in h.rooms}}) if h.id in gone else h for h in inv.hotels]
        return inv.model_copy(update={"hotels": hotels})
    out = without_flights(inv, d.flight_ids)
    return without_hotels(out, d.hotel_ids)


def affected_items(itn: Itinerary, d: Disruption, cat: Catalog) -> list[str]:
    """Ids of the booked flights / hotels / activities the disruption breaks."""
    hit: list[str] = []
    if d.kind in ("flight_cancelled", "supplier_failure"):
        legs = sorted(itn.flights, key=lambda leg: leg.dep_local)
        for i, leg in enumerate(legs):
            if leg.flight_id not in d.flight_ids:
                continue
            hit.append(leg.flight_id)
            # A cancelled leg breaks the same-day connection it belongs to: the carrier rebooks or
            # refunds the whole journey, so the connecting legs count as affected (not voluntary).
            for j in (i - 1, i + 1):
                if 0 <= j < len(legs) and legs[j].dep_local.date() == leg.dep_local.date() \
                        and (legs[j].dest == leg.origin or legs[j].origin == leg.dest):
                    hit.append(legs[j].flight_id)
    if d.kind in ("hotel_overbooked", "supplier_failure"):
        hit += [s.hotel_id for s in itn.stays if s.hotel_id in d.hotel_ids]
    if d.kind == "city_closed":
        days = set(closed_days(d))
        for s in itn.stays:
            nights = {s.check_in + timedelta(i) for i in range((s.check_out - s.check_in).days)}
            if s.city == d.city and nights & days:
                hit.append(s.hotel_id)
        hit += [leg.flight_id for leg in itn.flights if leg.dest == d.city and leg.arr_local.date() in days]
        hit += [a.activity_id for a in itn.activities if a.city == d.city and a.day in days]
    return list(dict.fromkeys(hit))


def describe(d: Disruption) -> str:
    if d.kind == "city_closed":
        return f"{d.city} closed {d.start:%d %b}-{d.end:%d %b}"
    if d.kind == "flight_cancelled":
        return f"flight(s) cancelled: {', '.join(d.flight_ids)}"
    if d.kind == "hotel_overbooked":
        return f"hotel overbooked: {', '.join(d.hotel_ids)}"
    return f"supplier failure: {', '.join([*d.flight_ids, *d.hotel_ids])}"
