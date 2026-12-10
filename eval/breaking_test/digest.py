"""Compact text rendering of the candidate inventory, given to the LLM-only baseline.

The baseline sees exactly the inventory Surely searches (same window, same cities, same hubs),
so the comparison is about planning ability, not about information.
"""

from __future__ import annotations

from datetime import timedelta

from surely_models import Inventory, TripSpec


def inventory_digest(inv: Inventory, spec: TripSpec) -> str:
    hubs = {c.code for c in inv.cities if c.hub}
    cities = {c.code for c in spec.cities}
    nodes = {spec.origin, *cities, *hubs}
    days = {spec.depart_earliest + timedelta(i) for i in range((spec.return_latest - spec.depart_earliest).days + 1)}
    iso = sorted(d.isoformat() for d in days)
    out = ["## CITIES (code, time zone, minimum connection time in minutes, connection hub?)"]
    out += [f"{c.code} {c.tz} mct={c.mct_minutes} hub={int(c.hub)}" for c in inv.cities if c.code in nodes]
    out += ["", "## TRANSFERS (per vehicle, one way; vehicles = ceil(travellers/4))"]
    out += [f"{t.city} price={t.price} duration_min={t.duration_min}" for t in inv.transfers if t.city in cities]
    out += ["", "## FLIGHTS (local times; price is per passenger)"]
    for f in inv.flights:
        if f.origin in nodes and f.dest in nodes and f.dep_local.date() in days:
            out.append(f"{f.id} {f.origin}>{f.dest} dep={f.dep_local:%m-%d %H:%M} arr={f.arr_local:%m-%d %H:%M} "
                       f"dur={f.duration_min} price={f.price} seats={f.seats_left} refundable={int(f.refundable)}")
    out += ["", "## HOTELS (per night: MM-DD:rate_per_room/rooms_left)"]
    for h in inv.hotels:
        if h.city in cities:
            nights = ",".join(f"{d[5:]}:{h.rate[d]}/{h.rooms[d]}" for d in iso if d in h.rate)
            out.append(f"{h.id} city={h.city} stars={h.stars} checkin={h.checkin_time:%H:%M} max_occupancy={h.max_occupancy} {nights}")
    out += ["", "## ACTIVITIES (open weekdays 0=Mon)"]
    for a in inv.activities:
        if a.city in cities:
            out.append(f"{a.id} city={a.city} tag={a.tag} dur={a.duration_min} price={a.price} "
                       f"open_days={''.join(map(str, a.open_weekdays))} hours={a.open_from:%H:%M}-{a.open_to:%H:%M}")
    return "\n".join(out)
