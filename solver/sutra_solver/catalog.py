"""Indexed, read-only view of an Inventory for the planner (built once per inventory)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sutra_models import Activity, Flight, Hotel, Inventory


class Catalog:
    def __init__(self, inv: Inventory) -> None:
        self.inv = inv
        self.city = {c.code: c for c in inv.cities}
        self.hubs = {c.code for c in inv.cities if c.hub}
        self.transfer = {t.city: t for t in inv.transfers}
        self.hotel: dict[str, Hotel] = {h.id: h for h in inv.hotels}
        self.flight: dict[str, Flight] = {f.id: f for f in inv.flights}
        self.activity: dict[str, Activity] = {a.id: a for a in inv.activities}
        self.hotels_by_city: dict[str, list[Hotel]] = defaultdict(list)
        self.activities_by_city: dict[str, list[Activity]] = defaultdict(list)
        self.flights_by_date: dict[date, list[Flight]] = defaultdict(list)
        for h in inv.hotels:
            self.hotels_by_city[h.city].append(h)
        for a in inv.activities:
            self.activities_by_city[a.city].append(a)
        tz = {c.code: ZoneInfo(c.tz) for c in inv.cities}
        self.utc: dict[str, tuple[datetime, datetime]] = {}
        self.ts: dict[str, tuple[int, int]] = {}  # (departure, arrival) as UTC epoch seconds
        for f in inv.flights:
            self.flights_by_date[f.dep_local.date()].append(f)
            dep = f.dep_local.replace(tzinfo=tz[f.origin]).astimezone(timezone.utc)
            arr = f.arr_local.replace(tzinfo=tz[f.dest]).astimezone(timezone.utc)
            self.utc[f.id] = (dep, arr)
            self.ts[f.id] = (int(dep.timestamp()), int(arr.timestamp()))
