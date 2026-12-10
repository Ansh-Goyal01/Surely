"""Diverse options (spec F4): three trips that differ in a way a traveller can feel, each saying how.

`planner.plan_options` returns three objectives (cheapest, best experience, most flexible) that often share one route.
Here the three are built so they differ in route order (via no-good cuts on the flight route pairs), hotel tier and
pace, then every one goes through the independent checker. The planner module itself is untouched, so the saved
breaking-test and impact-sim reports still describe exactly the code that produced them.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from pydantic import BaseModel
from surely_models import Itinerary, Relaxation, TripSpec

from surely_solver.catalog import Catalog
from surely_solver.engine import Engine
from surely_solver.planner import CPUS, Mode, Outcome, RepairContext, _Build, _S, _solve
from surely_solver.product.labels import hotel_area
from surely_solver.relax import probe
from surely_solver.utility import Weights

Emit = Callable[[dict], None]
LABELS = ("cheapest", "best_experience", "most_flexible")
ESCALATION_S = 6.0


class DiverseOption(BaseModel):
    itinerary: Itinerary
    differs: list[str] = []  # how this option differs from the cheapest / the others, in plain words


class DiverseResult(BaseModel):
    status: str  # ok | infeasible | unknown
    options: list[DiverseOption] = []
    relaxations: list[Relaxation] = []
    invalid: int = 0  # itineraries the checker rejected (must stay 0)
    seconds: float = 0.0
    counts: dict[str, int] = {}
    note: str = ""


class _DBuild(_Build):
    """_Build plus product-layer constraints: forbidden route sets and per-day activity caps."""

    def __init__(self, spec: TripSpec, cat: Catalog, w: Weights, prune: bool, *,
                 forbid: tuple[tuple[tuple[str, str], ...], ...] = (), day_caps: dict[date, int] | None = None,
                 floor: int = 0, rp: RepairContext | None = None, pins: dict[str, date] | None = None) -> None:
        super().__init__(spec, cat, w, rp, prune)
        self.forbid, self.day_caps, self.floor, self.pins = forbid, day_caps or {}, floor, pins or {}

    def build_constraints(self) -> None:
        super().build_constraints()
        if self.floor and self.act:
            # A complete trip is not an empty one: at least `floor` activities, half of them matching interests.
            self.m.add(_S(list(self.act.values())) >= min(self.floor, len(self.act)))
            liked = [v for (aid, _d, _s), v in self.act.items() if self.cat.activity[aid].tag in self.spec.interests]
            if liked:
                self.m.add(_S(liked) >= min(-(-self.floor // 2), len(liked)))
        for pairs in self.forbid:
            used = []
            for a, b in pairs:
                used.append(_S([v for fid, v in self.y.items()
                                if self.cat.flight[fid].origin == a and self.cat.flight[fid].dest == b]))
            if used:
                self.m.add(_S(used) <= len(used) - 1)  # at least one leg of that route is not used
        for (aid, d, _slot), v in self.act.items():
            if aid in self.pins and self.days[d] != self.pins[aid]:
                self.m.add(v == 0)  # the traveller moved this activity to one day: it may happen on no other
        by_day: dict[int, list] = {}
        for (_aid, d, _slot), v in self.act.items():
            if self.days[d] in self.day_caps:
                by_day.setdefault(d, []).append(v)
        for d, vs in by_day.items():
            self.m.add(_S(vs) <= self.day_caps[self.days[d]])


def route_of(itn: Itinerary) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((leg.origin, leg.dest) for leg in itn.flights))


def city_order(itn: Itinerary) -> list[str]:
    return [s.city for s in sorted(itn.stays, key=lambda s: s.check_in)]


def restricted_catalog(base: Catalog, areas: dict[str, str], avoid: Iterable[str] = ()) -> Catalog:
    """A catalog whose hotels in a city are limited to the wanted area (when the city has any hotel there), and
    without the activities the traveller swapped out."""
    wanted = {c: a for c, a in areas.items() if a != "any"}
    gone = set(avoid) & base.activity.keys()
    if not wanted and not gone:
        return base
    keep = []
    for h in base.inv.hotels:
        area = wanted.get(h.city)
        if area and hotel_area(h) != area and any(hotel_area(x) == area for x in base.hotels_by_city[h.city]):
            continue
        keep.append(h)
    acts = [a for a in base.inv.activities if a.id not in gone]
    return Catalog(base.inv.model_copy(update={"hotels": keep, "activities": acts}), parent=base)


def catalog_for(base: Catalog, brief) -> Catalog:
    """The catalog a brief plans against: its hotel areas and its swapped-out activities applied."""
    return restricted_catalog(base, brief.hotel_areas, brief.avoid_activities)


def count_candidates(spec: TripSpec, cat: Catalog) -> dict[str, int]:
    """Real counts of what the solver will consider (used for the progress messages)."""
    nodes = {spec.origin, *(c.code for c in spec.cities)} | cat.hubs
    flights = 0
    d = spec.depart_earliest
    while d <= spec.return_latest:
        flights += sum(1 for f in cat.flights_by_date.get(d, []) if f.origin in nodes and f.dest in nodes
                       and f.seats_left >= spec.travellers)
        d = date.fromordinal(d.toordinal() + 1)
    codes = [c.code for c in spec.cities]
    return {"flights": flights,
            "hotels": sum(1 for c in codes for h in cat.hotels_by_city[c] if h.stars >= spec.min_stars),
            "activities": sum(len(cat.activities_by_city[c]) for c in codes)}


def activity_floor(spec: TripSpec) -> int:
    """How many activities a complete trip has at least: about one per two nights, and one per city."""
    nights = spec.total_nights_max or (spec.return_latest - spec.depart_earliest).days
    return max(len(spec.cities), nights // 2)


def _variant(spec: TripSpec, cat: Catalog, weights: Weights, mode: Mode, *, forbid=(), day_caps=None, limit: float,
             workers: int, prune: bool, presolve: bool = False, floor: int = 0,
             repair: RepairContext | None = None, pins: dict[str, date] | None = None) -> Outcome:
    started = time.perf_counter()
    build = _DBuild(spec, cat, weights, prune, forbid=forbid, day_caps=day_caps, floor=floor, rp=repair, pins=pins)
    build.build_constraints()
    if repair is not None:  # minimal-change re-solve: start from the current trip and price every change
        build.add_baseline_hint()
    build.set_objective(mode)
    return _solve(build, build.m, mode, limit, workers, started, presolve)


def _anchor(spec: TripSpec, cat: Catalog, weights: Weights, day_caps, limit: float,
            floor: int, pins: dict[str, date] | None = None) -> tuple[Outcome | None, bool, bool]:
    """Cheapest plan with the same cascade the engine uses. Returns (outcome, escalated, proven_infeasible)."""
    steps = [(True, False, limit), (True, True, 2.0), (False, False, limit), (False, True, ESCALATION_S)]
    escalated = False
    status = "UNKNOWN"
    for prune, presolve, lim in steps:
        if presolve and status != "UNKNOWN":
            continue  # presolve retries only after a time-out, never after a proof
        out = _variant(spec, cat, weights, "cheapest", day_caps=day_caps, limit=lim, workers=CPUS, prune=prune,
                       presolve=presolve, floor=floor, pins=pins)
        status = out.status
        escalated = escalated or presolve
        if out.itinerary is not None:
            return out, escalated, False
        if not prune and status == "INFEASIBLE":
            return None, escalated, True
    return None, escalated, False


def _avg_stars(itn: Itinerary, cat: Catalog) -> float:
    stays = [cat.hotel[s.hotel_id].stars for s in itn.stays]
    return sum(stays) / len(stays) if stays else 0.0


def _difference(a: Itinerary, b: Itinerary, cat: Catalog) -> int:
    """How different two options are (higher = more different): route 3, hotel tier 2, price 1, activities 1."""
    score = 0
    if route_of(a) != route_of(b):
        score += 3
    if abs(_avg_stars(a, cat) - _avg_stars(b, cat)) >= 0.5:
        score += 2
    if abs(a.total_cost - b.total_cost) > 0.04 * max(a.total_cost, b.total_cost):
        score += 1
    if {x.activity_id for x in a.activities} != {x.activity_id for x in b.activities}:
        score += 1
    return score


def plan_diverse(engine: Engine, spec: TripSpec, *, cat: Catalog | None = None, day_caps: dict[date, int] | None = None,
                 time_limit: float = 0.8, emit: Emit | None = None, weights: Weights = Weights(),
                 pins: dict[str, date] | None = None) -> DiverseResult:
    started = time.perf_counter()
    cat = cat or engine.cat
    tell = emit or (lambda _e: None)
    counts = count_candidates(spec, cat)
    names = [cat.city[c.code].name for c in spec.cities]
    tell({"stage": "search", "counts": counts,
          "message": f"Checking {counts['flights']:,} flights, {counts['hotels']} hotels and {counts['activities']} "
                     f"activities for {' and '.join(names) if len(names) < 3 else ', '.join(names)}"})
    eng = copy.copy(engine)  # same checker and inventory; planning reads the (possibly area-restricted) catalog
    eng.cat = cat
    floor = activity_floor(spec)
    first, escalated, proven = _anchor(spec, cat, weights, day_caps, time_limit, floor, pins)
    if first is None and proven:  # the floor itself may be what is infeasible: a trip with fewer activities is still a trip
        floor = 0
        first, escalated, proven = _anchor(spec, cat, weights, day_caps, time_limit, 0, pins)
    if first is None or first.itinerary is None:
        relax = probe(spec, cat) if proven else []
        return DiverseResult(status="infeasible" if proven else "unknown", relaxations=relax, counts=counts,
                             seconds=round(time.perf_counter() - started, 3),
                             note="no valid trip satisfies every hard constraint" if proven
                             else "no solution found within the time limit")
    a_itn = first.itinerary
    tell({"stage": "anchor", "message": f"First valid trip found (cheapest so far: ₹{a_itn.total_cost:,}). "
                                        "Now looking for trips that are genuinely different."})
    several = len(spec.cities) >= 2
    star_floor = max(spec.min_stars, 4)
    spec_b = spec.model_copy(update={"min_stars": star_floor}) if star_floor > spec.min_stars else spec
    spec_c = spec.model_copy(update={"pace": "relaxed"}) if spec.pace != "relaxed" else spec
    forbid_a = (route_of(a_itn),) if several else ()
    half = max(2, CPUS // 2)

    def build_variant(vspec: TripSpec, mode: Mode) -> Outcome:
        """Try the most different version first, then relax: same route allowed, then no activity floor."""
        for forbid, fl in ((forbid_a, floor), ((), floor), ((), 0)):
            out = _variant(vspec, cat, weights, mode, forbid=forbid, day_caps=day_caps, limit=time_limit,
                           workers=half, prune=True, floor=fl, pins=pins)
            if out.itinerary is not None:
                return out
        return out

    def build_b() -> Outcome:
        return build_variant(spec_b, "utility")

    def build_c() -> Outcome:
        return build_variant(spec_c, "flex")

    with ThreadPoolExecutor(max_workers=2) as pool:
        fb, fc = pool.submit(build_b), pool.submit(build_c)
        b_out, c_out = fb.result(), fc.result()
    pool_itns = [a_itn] + [o.itinerary for o in (b_out, c_out) if o.itinerary is not None]
    proved = [eng.prove(i, spec) for i in pool_itns]
    valid = [p for p in proved if p.proof and p.proof.passed]
    invalid = len(proved) - len(valid)
    seen: set[str] = set()
    uniq = [i for i in valid if not (i.id in seen or seen.add(i.id))]
    chosen = _choose(uniq, cat)
    tell({"stage": "done", "message": f"{len(chosen)} valid trip{'s' if len(chosen) != 1 else ''} found, each checked "
                                      f"against all 12 rules."})
    return DiverseResult(status="ok" if chosen else "unknown", options=chosen, invalid=invalid, counts=counts,
                         seconds=round(time.perf_counter() - started, 3),
                         note=("synthetic inventory" + ("; used the slower full search" if escalated else "")))


def _choose(itns: list[Itinerary], cat: Catalog) -> list[DiverseOption]:
    if not itns:
        return []
    anchor = min(itns, key=lambda i: i.total_cost)
    rest = [i for i in itns if i.id != anchor.id]
    picked = [anchor]
    for cand in sorted(rest, key=lambda i: -_difference(anchor, i, cat)):
        if all(_difference(p, cand, cat) >= 2 for p in picked):  # must differ in route, tier or both price and activities
            picked.append(cand)
    # labels: cheapest first; of the others the higher utility is "best experience", the other "most flexible"
    others = sorted(picked[1:], key=lambda i: (-i.utility, i.total_cost))
    ordered = [anchor] + others
    out: list[DiverseOption] = []
    for label, itn in zip(LABELS, ordered, strict=False):
        labelled = itn.model_copy(update={"label": label})
        out.append(DiverseOption(itinerary=labelled, differs=_differs(labelled, ordered, cat)))
    return out


def _differs(itn: Itinerary, all_itns: list[Itinerary], cat: Catalog) -> list[str]:
    """Plain-language ways this option differs from the cheapest (or, for the cheapest, from the others)."""
    ref = all_itns[0] if itn is not all_itns[0] and itn.id != all_itns[0].id else (all_itns[1] if len(all_itns) > 1 else None)
    if ref is None:
        return ["The only trip that fits every rule."]
    names = lambda i: " → ".join(cat.city[c].name for c in city_order(i))  # noqa: E731
    out = []
    if route_of(itn) != route_of(ref):
        out.append(f"Different route: {names(itn)}" + (f" (instead of {names(ref)})" if names(itn) != names(ref) else
                                                        " with different flights or connections"))
    a, b = _avg_stars(itn, cat), _avg_stars(ref, cat)
    if abs(a - b) >= 0.5:
        out.append(f"Hotels average {a:.1f}★ (vs {b:.1f}★)")
    d = itn.total_cost - ref.total_cost
    if abs(d) > 0.04 * max(itn.total_cost, ref.total_cost):
        out.append(f"₹{abs(d):,} {'more' if d > 0 else 'less'} in total")
    fc = itn.free_cancellation_items - ref.free_cancellation_items
    if fc:
        out.append(f"{abs(fc)} {'more' if fc > 0 else 'fewer'} free-cancellation item{'s' if abs(fc) != 1 else ''}")
    n = len(itn.activities) - len(ref.activities)
    if n:
        out.append(f"{abs(n)} {'more' if n > 0 else 'fewer'} planned activit{'ies' if abs(n) != 1 else 'y'}")
    return out or ["Same shape as the other options, with different flights and rooms."]
