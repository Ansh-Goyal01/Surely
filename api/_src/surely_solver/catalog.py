"""Indexed, read-only view of an Inventory for the planner (built once per inventory)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from surely_models import Activity, Flight, Hotel, Inventory


DERIVED_CACHE_SIZE = 8  # disrupted views kept per catalog (one per distinct disruption)


class Catalog:
    def __init__(self, inv: Inventory, parent: Catalog | None = None) -> None:
        """`parent`: a catalog of an inventory this one was derived from (e.g. by a disruption); its per-flight
        UTC conversions are reused, since a disruption only removes flights and rooms."""
        self.inv = inv
        self._derived: dict[str, Catalog] = {}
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
            if parent is not None and f.id in parent.ts:
                self.utc[f.id], self.ts[f.id] = parent.utc[f.id], parent.ts[f.id]
                continue
            dep = f.dep_local.replace(tzinfo=tz[f.origin]).astimezone(timezone.utc)
            arr = f.arr_local.replace(tzinfo=tz[f.dest]).astimezone(timezone.utc)
            self.utc[f.id] = (dep, arr)
            self.ts[f.id] = (int(dep.timestamp()), int(arr.timestamp()))

    def derived(self, key: str, make: Callable[[Inventory], Inventory]) -> Catalog:
        """The catalog of `make(self.inv)`, cached under `key` (the inventory is read-only, so a disrupted view
        is the same for every booking repaired against the same disruption)."""
        if key not in self._derived:
            if len(self._derived) >= DERIVED_CACHE_SIZE:
                self._derived.pop(next(iter(self._derived)))
            self._derived[key] = Catalog(make(self.inv), parent=self)
        return self._derived[key]
