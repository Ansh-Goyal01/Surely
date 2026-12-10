"""CP-SAT trip planner (and, with a RepairContext, the penalty-aware repair solver).

Model: one "token" (the traveller) is in exactly one place at the end of every day (a "night").
Flights move the token; a flight may only leave an airport the traveller slept in the night
before, or reach it earlier the same day (connection), which enforces MCT and kills phantom
flight cycles. See docs/ASSUMPTIONS.md for the simplifications (visit each city once, one hotel
per city, no overnight flights, <=2 flights a day, activities only on full days in a city).
"""

from __future__ import annotations

import hashlib
import math
import os
import time as _time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from ortools.sat.python import cp_model
from surely_models import ActivityItem, FlightLeg, Itinerary, StayItem, TransferItem, TripSpec

from surely_solver.catalog import Catalog
from surely_solver.profiling import stage
from surely_solver.utility import (
    Weights,
    free_cancellation_items,
    hotel_is_flexible,
    itinerary_utility,
    season_month,
)

SLOTS = {"AM": (time(9, 0), time(13, 30)), "PM": (time(14, 0), time(19, 0))}
PACE_CAP = {"relaxed": 1, "moderate": 2, "packed": 2}
VEHICLE_SIZE = 4
CPUS = os.cpu_count() or 8
ROUTE_DAY_CAP = 3  # flights kept per (origin, dest, day); the generator makes 3, so nothing is pruned
# Pruned candidate set (top-K): tried first because it solves much faster. A pruned model is a subset of the
# full one, so a plan it finds is a real plan, but "infeasible" is only ever concluded from the full model.
PRUNED_ROUTE_DAY_CAP = 2  # cheapest flights kept per (origin, dest, day)
PRUNED_HOTELS = 3  # per city: the cheapest, plus the best-rated
PRUNED_ACTIVITIES = 4  # per city: required ones first, then matching interests, then the cheapest
Mode = Literal["cheapest", "utility", "flex", "repair"]
LABEL = {"cheapest": "cheapest", "utility": "best_experience", "flex": "most_flexible", "repair": "repaired"}


LE = cp_model.LinearExpr


def _S(terms: list) -> Any:
    """Linear-time sum (python's sum() is quadratic on OR-Tools expressions); 0 when empty."""
    return LE.sum(terms) if terms else 0


def _WS(terms: list, coefs: list[int]) -> Any:
    return LE.weighted_sum(terms, coefs) if terms else 0


def slot_of(start: datetime) -> str:
    return "AM" if start.time() < time(14, 0) else "PM"


@dataclass(frozen=True)
class RepairContext:
    baseline: Itinerary
    now: date
    locked_flights: frozenset[str] = frozenset()
    locked_hotels: frozenset[str] = frozenset()
    locked_activities: frozenset[str] = frozenset()
    banned_flights: frozenset[str] = frozenset()
    pen_flight: dict[str, int] = field(default_factory=dict)
    pen_stay: dict[str, int] = field(default_factory=dict)
    pen_activity: dict[str, int] = field(default_factory=dict)
    # Re-solve only the affected part of the trip: outside [first, last] every day keeps its booked night,
    # flights and activities (fixed variables). None: the whole trip may change.
    free_window: tuple[date, date] | None = None


@dataclass
class Outcome:
    status: str  # OPTIMAL | FEASIBLE | INFEASIBLE | UNKNOWN
    itinerary: Itinerary | None
    seconds: float
    objective: float | None = None
    detail: dict[str, Any] = field(default_factory=dict)


class _Build:
    def __init__(self, spec: TripSpec, cat: Catalog, w: Weights, rp: RepairContext | None,
                 prune: bool = False) -> None:
        self.spec, self.cat, self.w, self.rp = spec, cat, w, rp
        self.prune = prune
        self.route_day_cap = PRUNED_ROUTE_DAY_CAP if prune else ROUTE_DAY_CAP
        self.m = cp_model.CpModel()
        n = (spec.return_latest - spec.depart_earliest).days + 1
        self.days = [spec.depart_earliest + timedelta(i) for i in range(n)]
        self.D = n
        self.home = spec.origin
        self.rules = {r.code: r for r in spec.cities}
        for code in [self.home, *self.rules]:
            if code not in cat.city:
                raise ValueError(f"unknown city {code}")
        self.stay_codes = [self.home, *self.rules]
        self.nodes = set(self.stay_codes) | cat.hubs
        self.trav = spec.travellers
        self.vehicles = math.ceil(self.trav / VEHICLE_SIZE)
        self.y: dict[str, Any] = {}
        self.out: dict[tuple[int, str], list] = {}
        self.inn: dict[tuple[int, str], list] = {}
        self.loc: dict[tuple[str, int], Any] = {}
        self.z: dict[str, Any] = {}
        self.wv: dict[tuple[str, int], Any] = {}
        self.act: dict[tuple[str, int, str], Any] = {}
        self.nights: dict[str, Any] = {}
        self.visited: dict[str, Any] = {}
        # Repair neighbourhood: days outside the free window only get variables for what is booked on them.
        self.fixed_days: set[int] = set()
        self.base_flights: set[str] = set()
        self.base_acts: set[tuple[str, int, str]] = set()
        if rp is not None:
            self.base_flights = {leg.flight_id for leg in rp.baseline.flights}
            self.base_acts = {(a.activity_id, (a.day - self.days[0]).days, slot_of(a.start_local))
                              for a in rp.baseline.activities}
            if rp.free_window is not None:
                first, last = rp.free_window
                self.fixed_days = {d for d, day in enumerate(self.days) if day < first or day > last}

    # ---- location helpers ------------------------------------------------------------
    def prev(self, c: str, d: int):
        if d == 0:
            return 1 if c == self.home else 0
        return self.loc[(c, d - 1)] if c in self.loc_codes else 0

    def cur(self, c: str, d: int):
        return self.loc[(c, d)] if c in self.loc_codes else 0

    # ---- construction ----------------------------------------------------------------
    def build(self, mode: Mode, exclude) -> None:
        self.build_constraints()
        self.set_objective(mode)
        for sig in exclude:
            self.exclude(sig)

    def build_constraints(self) -> None:
        self.loc_codes = set(self.stay_codes)
        self._flights()
        self._location()
        self._hotels()
        self._activities()
        self._prepare_objective()

    def fix(self, var, value: int) -> None:
        """Fix a variable in the model itself (its domain becomes {value}) rather than adding a constraint:
        with presolve off, CP-SAT then never branches on it."""
        domain = self.m.proto.variables[var.index].domain
        domain.clear()
        domain.extend([value, value])

    def _baseline_sleeps(self) -> dict[tuple[str, int], int]:
        """Where the booked trip sleeps each night (home when no stay covers the night)."""
        rp, D = self.rp, self.D
        assert rp is not None
        sleeps = {(c, d): 0 for c in self.stay_codes for d in range(D)}
        for st in rp.baseline.stays:
            for i in range((st.check_out - st.check_in).days):
                d = (st.check_in - self.days[0]).days + i
                if 0 <= d < D and (st.city, d) in sleeps:
                    sleeps[(st.city, d)] = 1
        for d in range(D):
            if all(sleeps[(c, d)] == 0 for c in self.stay_codes):
                sleeps[(self.home, d)] = 1
        return sleeps

    def add_baseline_hint(self) -> None:
        """Repair warm start: the current booking (a complete assignment), which is already close to a valid plan."""
        rp = self.rp
        assert rp is not None
        on = {leg.flight_id for leg in rp.baseline.flights}
        sleeps = self._baseline_sleeps()
        for key, val in sleeps.items():
            self.m.add_hint(self.loc[key], val)
        for fid, var in self.y.items():
            self.m.add_hint(var, 1 if fid in on else 0)
        base_hotels = {st.hotel_id for st in rp.baseline.stays}
        for hid, var in self.z.items():
            self.m.add_hint(var, 1 if hid in base_hotels else 0)
        for (hid, d), var in self.wv.items():
            self.m.add_hint(var, 1 if hid in base_hotels and sleeps[(self.cat.hotel[hid].city, d)] else 0)
        base_acts = {(a.activity_id, (a.day - self.days[0]).days, slot_of(a.start_local)) for a in rp.baseline.activities}
        for key, var in self.act.items():
            self.m.add_hint(var, 1 if key in base_acts else 0)
        for c in self.rules:
            self.m.add_hint(self.visited[c], 1 if any(st.city == c for st in rp.baseline.stays) else 0)

    def fix_outside_window(self) -> None:
        """Re-solve only the affected part of the trip: every day outside the free window keeps its booked night,
        its booked flights (and no others) and its booked activities, as fixed variables."""
        sleeps = self._baseline_sleeps()
        for d in self.fixed_days:
            for c in self.stay_codes:
                self.fix(self.loc[(c, d)], sleeps[(c, d)])
            for f in self.cat.flights_by_date.get(self.days[d], []):
                if f.id in self.y:  # only booked flights were created on these days
                    self.fix(self.y[f.id], 1)
        for key, var in self.act.items():
            if key[1] in self.fixed_days:  # only booked activities were created on these days
                self.fix(var, 1)

    def exclude(self, sig: tuple[str, ...]) -> None:
        """No-good cut: forbid any plan whose flights contain this whole flight set."""
        present = [self.y[f] for f in sig if f in self.y]
        if present:
            self.m.add(sum(present) <= len(sig) - 1)

    def _flights(self) -> None:
        banned = self.rp.banned_flights if self.rp else frozenset()
        for d, day in enumerate(self.days):
            per_route: dict[tuple[str, str], list] = {}
            for f in self.cat.flights_by_date.get(day, []):
                if d in self.fixed_days and f.id not in self.base_flights:
                    continue  # outside the repair window only the booked flights exist
                if (f.origin in self.nodes and f.dest in self.nodes and f.seats_left >= self.trav
                        and f.id not in banned and f.arr_local.date() == day):
                    per_route.setdefault((f.origin, f.dest), []).append(f)
            for flights in per_route.values():
                for f in sorted(flights, key=lambda x: x.price)[: self.route_day_cap]:
                    self.y[f.id] = self.m.new_bool_var(f"y_{f.id}")
                    self.out.setdefault((d, f.origin), []).append(f)
                    self.inn.setdefault((d, f.dest), []).append(f)

    def _location(self) -> None:
        m, D = self.m, self.D
        for c in self.stay_codes:
            for d in range(D):
                self.loc[(c, d)] = m.new_bool_var(f"loc_{c}_{d}")
        for d in range(D):
            m.add(sum(self.loc[(c, d)] for c in self.stay_codes) == 1)
        m.add(self.loc[(self.home, D - 1)] == 1)
        for d in range(D):
            todays = [self.y[f.id] for f in self.cat.flights_by_date.get(self.days[d], []) if f.id in self.y]
            if todays:
                m.add(_S(todays) <= 2)
            for b in self.nodes:
                ins = [self.y[f.id] for f in self.inn.get((d, b), [])]
                outs = [self.y[f.id] for f in self.out.get((d, b), [])]
                m.add(self.prev(b, d) + _S(ins) == self.cur(b, d) + _S(outs))
                mct = self.cat.city[b].mct_minutes * 60
                arrivals = [(self.cat.ts[g.id][1] + mct, self.y[g.id]) for g in self.inn.get((d, b), [])]
                for f in self.out.get((d, b), []):
                    support = self.prev(b, d)
                    if b in self.cat.hubs:
                        dep = self.cat.ts[f.id][0]
                        support = support + _S([v for ready, v in arrivals if ready <= dep])
                    m.add(self.y[f.id] <= support)
        for c in self.stay_codes:
            starts = []
            for d in range(D):
                s = m.new_bool_var(f"s_{c}_{d}")
                m.add(s >= self.loc[(c, d)] - self.prev(c, d))
                starts.append(s)
            m.add(sum(starts) <= 1)  # each city is entered at most once
        for c, rule in self.rules.items():
            self.nights[c] = sum(self.loc[(c, d)] for d in range(D))
            v = self.visited[c] = m.new_bool_var(f"visited_{c}")
            m.add(self.nights[c] >= rule.min_nights * v)
            m.add(self.nights[c] <= rule.max_nights * v)
            if rule.must:
                m.add(v == 1)
        lo, hi = self.spec.total_nights_min, self.spec.total_nights_max
        total = sum(self.nights.values())
        if lo is not None:
            m.add(total >= lo)
        if hi is not None:
            m.add(total <= hi)

    def _hotels(self) -> None:
        m, spec = self.m, self.spec
        soft_stars = spec.tags.get("min_stars") is not None and spec.tags["min_stars"].kind == "soft"
        self.star_penalty = 0
        hotel_terms: list = []
        hotel_coefs: list[int] = []
        for c in self.rules:
            hs = [h for h in self.cat.hotels_by_city[c] if soft_stars or h.stars >= spec.min_stars]
            if self.prune:
                hs = self._top_hotels(hs)
            for h in hs:
                self.z[h.id] = m.new_bool_var(f"z_{h.id}")
            m.add(sum(self.z[h.id] for h in hs) == self.visited[c])
            tdur = self.cat.transfer[c].duration_min if c in self.cat.transfer else 0
            for h in hs:
                rooms = math.ceil(self.trav / h.max_occupancy)
                if soft_stars and h.stars < spec.min_stars:
                    self.star_penalty += self.z[h.id] * (spec.min_stars - h.stars) * spec.tags["min_stars"].weight * 500
                for d, day in enumerate(self.days):
                    iso = day.isoformat()
                    here = self.loc[(c, d)]
                    if h.rooms.get(iso, 0) < rooms or iso not in h.rate:
                        m.add_bool_or([~self.z[h.id], ~here])
                        continue
                    w = self.wv[(h.id, d)] = m.new_bool_var(f"w_{h.id}_{d}")
                    m.add(w <= self.z[h.id])
                    m.add(w <= here)
                    m.add(w >= self.z[h.id] + here - 1)
                    hotel_terms.append(w)
                    hotel_coefs.append(h.rate[iso] * rooms)
                    opens = datetime.combine(day, h.checkin_time)
                    for f in self.inn.get((d, c), []):
                        if f.arr_local + timedelta(minutes=tdur) < opens:
                            m.add_bool_or([~self.y[f.id], ~here, ~self.z[h.id]])
        self.hotel_cost = _WS(hotel_terms, hotel_coefs)

    def _mean_rate(self, h) -> float:
        rates = [h.rate[d.isoformat()] for d in self.days if d.isoformat() in h.rate]
        return sum(rates) / len(rates) if rates else math.inf

    def _top_hotels(self, hs: list) -> list:
        """Top-K hotels in one city: the cheapest over the trip window, plus the best-rated one."""
        if len(hs) <= PRUNED_HOTELS:
            return hs
        by_rate = sorted(hs, key=self._mean_rate)
        keep = by_rate[: PRUNED_HOTELS - 1]
        best = max(hs, key=lambda h: (h.stars, -self._mean_rate(h)))
        keep.append(best if best not in keep else by_rate[PRUNED_HOTELS - 1])
        return keep

    def _candidate_activities(self, city: str) -> list:
        """All activities in a city, or with pruning the top-K: required ones (by id or tag) always, then those
        matching the traveller's interests, then the cheapest."""
        acts = self.cat.activities_by_city[city]
        if not self.prune or len(acts) <= PRUNED_ACTIVITIES:
            return acts
        spec = self.spec
        must = [a for a in acts if a.id in spec.required_activity_ids or a.tag in spec.required_activity_tags]
        rest = sorted((a for a in acts if a not in must), key=lambda a: (a.tag not in spec.interests, a.price))
        return must + rest[: max(0, PRUNED_ACTIVITIES - len(must))]

    def _activities(self) -> None:
        m, spec = self.m, self.spec
        cap = PACE_CAP[spec.pace]
        for c in self.rules:
            for a in self._candidate_activities(c):
                for d, day in enumerate(self.days):
                    if d == 0 or day.weekday() not in a.open_weekdays:
                        continue
                    if self.rp and day >= self.rp.now and (day - self.rp.now).days < a.booking_cutoff_days:
                        continue
                    for slot, (s0, s1) in SLOTS.items():
                        if d in self.fixed_days and (a.id, d, slot) not in self.base_acts:
                            continue  # outside the repair window only the booked activities exist
                        start = datetime.combine(day, max(s0, a.open_from))
                        end = start + timedelta(minutes=a.duration_min)
                        if end.date() != day or end.time() > min(s1, a.open_to):
                            continue
                        v = self.act[(a.id, d, slot)] = m.new_bool_var(f"a_{a.id}_{d}_{slot}")
                        m.add(v <= self.loc[(c, d)])
                        m.add(v <= self.loc[(c, d - 1)])
        by_slot: dict[tuple[int, str], list] = {}
        by_day: dict[int, list] = {}
        by_act: dict[str, list] = {}
        for (aid, d, slot), v in self.act.items():
            by_slot.setdefault((d, slot), []).append(v)
            by_day.setdefault(d, []).append(v)
            by_act.setdefault(aid, []).append(v)
        for group in (*by_slot.values(), *by_act.values()):
            m.add(sum(group) <= 1)
        for group in by_day.values():
            m.add(sum(group) <= cap)
        for aid in spec.required_activity_ids:
            m.add(sum(by_act.get(aid, [])) >= 1)
        for tag in spec.required_activity_tags:
            tagged = [v for (aid, _d, _s), v in self.act.items() if self.cat.activity[aid].tag == tag]
            m.add(sum(tagged) >= 1)

    # ---- objective -------------------------------------------------------------------
    def _prepare_objective(self) -> None:
        m, w, cat = self.m, self.w, self.cat
        flights = _WS(list(self.y.values()), [cat.flight[f].price * self.trav for f in self.y])
        transfers = _WS([self.visited[c] for c in self.rules if c in cat.transfer],
                        [2 * cat.transfer[c].price * self.vehicles for c in self.rules if c in cat.transfer])
        acts = _WS(list(self.act.values()), [cat.activity[a].price * self.trav for (a, _d, _s) in self.act])
        self.cost = flights + self.hotel_cost + transfers + acts
        m.add(self.cost <= self.spec.budget)
        interests = set(self.spec.interests)
        month = season_month(self.spec)
        utility_terms = list(self.act.values()) + list(self.z.values())
        utility_coefs = [w.interest_activity if cat.activity[a].tag in interests else w.other_activity
                         for (a, _d, _s) in self.act]
        utility_coefs += [cat.hotel[h].stars * w.star_point
                          + cat.city[cat.hotel[h].city].season.get(month, 5) * w.season_point for h in self.z]
        self.utility = _WS(utility_terms, utility_coefs)
        flex_terms = [self.z[h] for h in self.z if hotel_is_flexible(cat, h)]
        flex_terms += [self.y[f] for f in self.y if cat.flight[f].refundable]
        self.flex = _S(flex_terms)
        self.repair_terms = None

    def set_objective(self, mode: Mode, model: cp_model.CpModel | None = None) -> None:
        """Set the objective on `model` (default: the build's own); constraints are built once."""
        m, w = model or self.m, self.w
        base = self.cost + self.star_penalty
        if mode == "cheapest":
            m.minimize(base)
        elif mode == "utility":
            m.minimize(base - w.rupees_per_point * self.utility)
        elif mode == "flex":
            m.minimize(base - w.flex_item_rupees * self.flex)
        else:
            if self.repair_terms is None:
                self.repair_terms = self._repair_terms()
            m.minimize(base + self.repair_terms - w.rupees_per_point * self.utility)

    def _repair_terms(self):
        rp, m, w = self.rp, self.m, self.w
        assert rp is not None
        penalty, changes = 0, 0
        base_flights = {leg.flight_id for leg in rp.baseline.flights}
        for fid in rp.locked_flights:
            self.fix(self.y[fid], 1) if fid in self.y else m.add(False)
        for leg in rp.baseline.flights:
            kept = self.y.get(leg.flight_id, 0)
            penalty += (1 - kept) * rp.pen_flight.get(leg.flight_id, 0)
            changes += 1 - kept
        changes += sum(v for fid, v in self.y.items() if fid not in base_flights)
        base_hotels = {s.hotel_id for s in rp.baseline.stays}
        for st in rp.baseline.stays:
            nights = [(st.check_in - self.days[0]).days + i for i in range((st.check_out - st.check_in).days)]
            ws = [self.wv.get((st.hotel_id, d)) for d in nights]
            if st.hotel_id not in self.z or any(x is None for x in ws):
                kept = 0
                if st.hotel_id in rp.locked_hotels:
                    m.add(False)
            else:
                kept = m.new_bool_var(f"kept_{st.hotel_id}")
                for x in ws:
                    m.add(kept <= x)
                m.add(kept >= sum(ws) - (len(ws) - 1))
                if st.hotel_id in rp.locked_hotels:  # a locked stay: the stay and each of its nights are fixed
                    self.fix(kept, 1)
                    self.fix(self.z[st.hotel_id], 1)
                    for x in ws:
                        self.fix(x, 1)
            penalty += (1 - kept) * rp.pen_stay.get(st.hotel_id, 0)
            changes += 1 - kept
        changes += sum(v for hid, v in self.z.items() if hid not in base_hotels)
        base_acts = set()
        for a in rp.baseline.activities:
            key = (a.activity_id, (a.day - self.days[0]).days, slot_of(a.start_local))
            base_acts.add(key)
            kept = self.act.get(key, 0)
            if a.day < rp.now or a.activity_id in rp.locked_activities:  # consumed or locked: cannot change
                self.fix(self.act[key], 1) if key in self.act else m.add(False)
            penalty += (1 - kept) * rp.pen_activity.get(a.activity_id, 0)
            changes += 1 - kept
        changes += sum(v for key, v in self.act.items() if key not in base_acts)
        return penalty + w.change_rupees * changes

    # ---- extraction ------------------------------------------------------------------
    def extract(self, solver: cp_model.CpSolver, mode: Mode) -> Itinerary:
        cat, spec = self.cat, self.spec
        legs_f = sorted((cat.flight[f] for f, v in self.y.items() if solver.boolean_value(v)),
                        key=lambda f: cat.utc[f.id][0])
        legs = [FlightLeg(flight_id=f.id, origin=f.origin, dest=f.dest, dep_local=f.dep_local,
                          arr_local=f.arr_local, price_per_pax=f.price) for f in legs_f]
        stays, transfers = [], []
        for c in self.rules:
            ds = [d for d in range(self.D) if solver.boolean_value(self.loc[(c, d)])]
            if not ds:
                continue
            h = next(cat.hotel[hid] for hid in self.z
                     if cat.hotel[hid].city == c and solver.boolean_value(self.z[hid]))
            ci, co = self.days[ds[0]], self.days[ds[-1]] + timedelta(days=1)
            rooms = math.ceil(self.trav / h.max_occupancy)
            rates = [h.rate[(ci + timedelta(i)).isoformat()] for i in range((co - ci).days)]
            stays.append(StayItem(hotel_id=h.id, city=c, check_in=ci, check_out=co, rooms=rooms,
                                  nightly_rates=rates, total=sum(rates) * rooms))
            t = cat.transfer.get(c)
            arrive = [f for f in legs_f if f.dest == c and f.arr_local.date() == ci][-1]
            leave = [f for f in legs_f if f.origin == c and f.dep_local.date() == co][0]
            for kind, f in (("arrival", arrive), ("departure", leave)):
                transfers.append(TransferItem(city=c, kind=kind, flight_id=f.id,
                                              duration_min=t.duration_min if t else 0,
                                              price=(t.price if t else 0) * self.vehicles))
        acts = []
        for (aid, d, slot), v in self.act.items():
            if solver.boolean_value(v):
                a = cat.activity[aid]
                start = datetime.combine(self.days[d], max(SLOTS[slot][0], a.open_from))
                acts.append(ActivityItem(activity_id=aid, city=a.city, day=self.days[d], start_local=start,
                                         end_local=start + timedelta(minutes=a.duration_min),
                                         price_per_pax=a.price))
        acts.sort(key=lambda a: a.start_local)
        total = (sum(leg.price_per_pax for leg in legs) * self.trav + sum(s.total for s in stays)
                 + sum(t.price for t in transfers) + sum(a.price_per_pax for a in acts) * self.trav)
        ident = hashlib.sha1("|".join([*(f.id for f in legs_f), *(s.hotel_id for s in stays),
                                       *(a.activity_id for a in acts)]).encode()).hexdigest()[:10]
        itn = Itinerary(id=f"itn-{ident}", label=LABEL[mode], travellers=self.trav, flights=legs,
                        stays=stays, transfers=transfers, activities=acts, total_cost=total,
                        utility=0, free_cancellation_items=0)
        return itn.model_copy(update={"utility": itinerary_utility(itn, cat, spec, self.w),
                                      "free_cancellation_items": free_cancellation_items(itn, cat)})


def _solve(build: _Build, model: cp_model.CpModel, mode: Mode, time_limit: float, workers: int,
           started: float, presolve: bool = True) -> Outcome:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.cp_model_presolve = presolve  # presolve alone can eat a 1 s budget on big trips
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = 7
    status = solver.solve(model)
    name = solver.status_name(status)
    detail = {"flight_vars": len(build.y), "wall_s": solver.wall_time}
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        itn = build.extract(solver, mode)
        detail["solution"] = list(solver.response_proto.solution)
        return Outcome(name, itn, _time.perf_counter() - started, solver.objective_value, detail)
    return Outcome(name, None, _time.perf_counter() - started, None, detail)


def plan(spec: TripSpec, cat: Catalog, mode: Mode = "utility", *, time_limit: float = 1.0,
         weights: Weights = Weights(), repair: RepairContext | None = None,
         exclude: tuple[tuple[str, ...], ...] = (), workers: int = 8, presolve: bool = True,
         prune: bool = False) -> Outcome:
    """Solve one objective (used by relaxation probing and repair). CP-SAT returns the best plan found
    within `time_limit` (FEASIBLE) even when it has not proven it optimal."""
    started = _time.perf_counter()
    with stage("model_build"):
        build = _Build(spec, cat, weights, repair, prune)
        build.build(mode, exclude)
        if repair is not None:
            build.add_baseline_hint()
            if repair.free_window is not None:
                build.fix_outside_window()
    with stage("solve"):
        return _solve(build, build.m, mode, time_limit, workers, started, presolve)


def flight_signature(itn: Itinerary) -> tuple[str, ...]:
    return tuple(sorted(leg.flight_id for leg in itn.flights))


def plan_options(spec: TripSpec, cat: Catalog, *, time_limit: float = 0.7,
                 weights: Weights = Weights(), workers: int = max(2, CPUS // 2),
                 first_limit: float | None = None, fast: bool = True,
                 prune: bool = False) -> tuple[list[Outcome], list[Outcome]]:
    """Up to three distinct itineraries: cheapest, best experience, most flexible.

    The constraints are built once. The cheapest objective is solved first (all cores, the
    anchor: it also proves infeasibility quickly). The other two objectives then run
    concurrently on clones of the model, warm-started from the anchor plan. Two objectives
    that land on the very same itinerary are returned once, so "up to three" is literal.
    `fast` skips CP-SAT presolve (interactive latency); evaluation runs pass fast=False.
    `prune` uses the top-K candidate set (see PRUNED_*). The anchor solve uses every CPU; the two
    alternatives run side by side with `workers` each (half the CPUs by default).
    Returns (outcomes that have an itinerary, every raw outcome).
    """
    started = _time.perf_counter()
    with stage("model_build"):
        build = _Build(spec, cat, weights, None, prune)
        build.build_constraints()
        first_model = build.m.clone()
        build.set_objective("cheapest", first_model)
    with stage("solve_cheapest"):
        first = _solve(build, first_model, "cheapest", first_limit or time_limit, CPUS, started, not fast)
    raw = [first]
    if first.itinerary is None:
        return [], raw
    solution = first.detail["solution"]

    def run(mode: Mode) -> Outcome:
        model = build.m.clone()
        build.set_objective(mode, model)
        model.proto.solution_hint.vars.extend(range(len(solution)))
        model.proto.solution_hint.values.extend(solution)
        return _solve(build, model, mode, time_limit, workers, started, not fast)

    with stage("solve_alternatives"), ThreadPoolExecutor(max_workers=2) as pool:
        raw += list(pool.map(run, ("utility", "flex")))
    got: list[Outcome] = []
    seen: set[str] = set()
    for out in raw:
        if out.itinerary is not None and out.itinerary.id not in seen:
            seen.add(out.itinerary.id)
            got.append(out)
    return got, raw
