"""Penalty-aware repair: re-solve a booked trip after a disruption with booked items locked.

Objective (planner, mode "repair"):  total_cost + sum(cancellation penalties, evaluated against
each item's LCD at the disruption date) + w_change x changed items - w_util x utility.
Locked: items already consumed (past), and items the advisor marks "keep".
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta

from surely_models import ChangedItem, CityRule, Frozen, Itinerary, RepairProposal, TripSpec

from surely_solver.catalog import Catalog
from surely_solver.disruption import Disruption, affected_items, apply_disruption, closed_days
from surely_solver.planner import CPUS, RepairContext, plan
from surely_solver.policies import item_policies
from surely_solver.profiling import stage
from surely_solver.recommend import recommend
from surely_solver.utility import Weights

DEFAULT_SLACK = 0.20  # the repaired trip may cost up to 20% above the original budget
SUBSTITUTES = 3  # extra optional cities offered when a destination is closed
NAIVE_WORKERS = 2  # the comparison re-plan runs alongside the repair; it must not slow the repair down
REPAIR_WORKERS = max(2, CPUS - NAIVE_WORKERS)
WINDOW_MARGIN = timedelta(days=1)  # free days kept on each side of the affected dates (arrival/departure days)


class PolicyOutcome(Frozen):
    name: str  # cancel_refund | naive_replan | surely_repair
    trip_retained: bool
    gtv_retained: int
    penalties: int
    extra_cost: int  # customer's extra cash vs the original booking
    changed_items: int


@dataclass
class RepairOutcome:
    status: str
    proposal: RepairProposal | None
    seconds: float
    spec: TripSpec  # the (budget-stretched) spec the proposal must be checked against
    policies: list[PolicyOutcome]


def _ids(itn: Itinerary) -> dict[str, set[str]]:
    return {"flight": {leg.flight_id for leg in itn.flights}, "stay": {s.hotel_id for s in itn.stays},
            "activity": {a.activity_id for a in itn.activities}}


def _penalties(itn: Itinerary, cat: Catalog, now: date, affected: set[str], waive: bool) -> dict[str, int]:
    return {p.item_id: (0 if waive and p.item_id in affected else p.penalty_now) for p in item_policies(itn, cat, now)}


def repair_spec(spec: TripSpec, d: Disruption, cat2: Catalog, slack: float) -> TripSpec:
    """The request the repaired trip must satisfy. If a destination is closed, it becomes optional
    (an advisor would substitute another city) and a few explainable substitutes are offered, also
    optional. Every other hard constraint, and the total number of nights, stay as booked."""
    update: dict = {"budget": int(spec.budget * (1 + slack))}
    if d.kind == "city_closed" and d.city:
        rules = [c.model_copy(update={"must": False}) if c.code == d.city else c for c in spec.cities]
        have = {c.code for c in spec.cities}
        ranked = recommend(cat2, origin=spec.origin, interests=list(spec.interests), month=spec.depart_earliest.month,
                           travellers=spec.travellers, budget=spec.budget, nights=3, limit=14)
        subs = [r.city for r in ranked if r.city not in have][:SUBSTITUTES]
        update["cities"] = rules + [CityRule(code=c, must=False, min_nights=1, max_nights=5) for c in subs]
    return spec.model_copy(update=update)


def tied_items(itn: Itinerary, affected: set[str]) -> set[str]:
    """Items that cannot be kept once an affected stay changes: the flight arriving on its check-in day, the
    flight leaving on its check-out day (a closed city cannot be flown out of either) and its activities."""
    tied: set[str] = set()
    for s in itn.stays:
        if s.hotel_id not in affected:
            continue
        tied |= {leg.flight_id for leg in itn.flights
                 if (leg.dest == s.city and leg.arr_local.date() == s.check_in)
                 or (leg.origin == s.city and leg.dep_local.date() == s.check_out)}
        tied |= {a.activity_id for a in itn.activities if a.city == s.city and s.check_in <= a.day < s.check_out}
    return tied


def affected_window(itn: Itinerary, affected: set[str], d: Disruption) -> tuple[date, date] | None:
    """The days the repair may change: the dates of every affected item (and of a closure), widened by a day on
    each side so the trip can be re-routed in and out. None when nothing dated is affected."""
    dates: list[date] = list(closed_days(d))
    for s in itn.stays:
        if s.hotel_id in affected:
            dates += [s.check_in, s.check_out]
    dates += [leg.dep_local.date() for leg in itn.flights if leg.flight_id in affected]
    dates += [a.day for a in itn.activities if a.activity_id in affected]
    if not dates:
        return None
    return min(dates) - WINDOW_MARGIN, max(dates) + WINDOW_MARGIN


def build_proposal(old: Itinerary, new: Itinerary, pen: dict[str, int]) -> RepairProposal:
    before, after = _ids(old), _ids(new)
    kept = sorted(i for kind in before for i in before[kind] & after[kind])
    changed: list[ChangedItem] = []
    cancelled: list[str] = []
    for kind in ("flight", "stay", "activity"):
        gone, added = sorted(before[kind] - after[kind]), sorted(after[kind] - before[kind])
        for i, g in enumerate(gone):
            if i < len(added):
                changed.append(ChangedItem(kind=kind, before=g, after=added[i]))
            else:
                cancelled.append(g)
        changed += [ChangedItem(kind=kind, before=None, after=a) for a in added[len(gone):]]
    removed = [i for kind in before for i in before[kind] - after[kind]]
    return RepairProposal(
        kept=kept, changed=changed, cancelled=cancelled, penalties_paid=sum(pen.get(i, 0) for i in removed),
        price_delta=new.total_cost - old.total_cost, change_count=len(changed) + len(cancelled), itinerary=new)


def propose_repair(spec: TripSpec, itn: Itinerary, d: Disruption, cat: Catalog, *, keep: frozenset[str] = frozenset(),
                   time_limit: float = 1.0, slack: float = DEFAULT_SLACK, weights: Weights = Weights(),
                   waive_force_majeure: bool = False) -> RepairOutcome:
    """Supplier-initiated cancellations (flight, overbooking, supplier failure) carry no penalty;
    a city closure is force majeure and, conservatively, still incurs the item's normal penalty
    unless `waive_force_majeure` is set (we do not know that suppliers would waive it)."""
    now = d.at
    with stage("disruption_index"):  # cached per disruption: every booking hit by the same event shares it
        cat2 = cat.derived(d.model_dump_json(exclude={"at", "note"}), lambda inv: apply_disruption(inv, d))
    with stage("penalties"):
        affected = set(affected_items(itn, d, cat))
        waive = d.kind != "city_closed" or waive_force_majeure
        pen = _penalties(itn, cat, now, affected, waive)
    consumed_f = {leg.flight_id for leg in itn.flights if leg.dep_local.date() < now}
    consumed_h = {s.hotel_id for s in itn.stays if s.check_in < now}
    ids = _ids(itn)
    flights, hotels, acts = ids["flight"], ids["stay"], ids["activity"]
    # Items we would pay to change and that the disruption does not touch: try hard to keep them. Items tied to
    # an affected stay (the flights into and out of it, its activities) can never be kept, so they are not locked.
    tied = tied_items(itn, affected)
    costly = {i for i, p in pen.items() if p > 0 and i not in affected and i not in tied}
    with stage("repair_spec"):
        spec2 = repair_spec(spec, d, cat2, slack)

    window = affected_window(itn, affected, d)

    def context(lock_costly: bool, local: bool) -> RepairContext:
        extra = costly if lock_costly else set()
        return RepairContext(
            baseline=itn, now=now, locked_flights=frozenset(consumed_f | (keep & flights) | (extra & flights)),
            locked_hotels=frozenset(consumed_h | (keep & hotels) | (extra & hotels)),
            locked_activities=frozenset(extra & acts),
            pen_flight={i: p for i, p in pen.items() if i in flights},
            pen_stay={i: p for i, p in pen.items() if i in hotels},
            pen_activity={i: p for i, p in pen.items() if i in acts},
            free_window=window if local else None)

    def solve(lock: bool, limit: float, local: bool = False):
        return plan(spec2, cat2, "repair", time_limit=limit, weights=weights, repair=context(lock, local),
                    workers=REPAIR_WORKERS, presolve=False)

    # The naive re-plan used for the comparison is independent of the repair: run it alongside, on few cores.
    pool = ThreadPoolExecutor(max_workers=1)
    naive_future = pool.submit(plan, spec2, cat2, "cheapest", time_limit=time_limit, workers=NAIVE_WORKERS,
                               presolve=False)
    # Cascade, smallest problem first. Re-solve only the affected part of the trip (every day outside the
    # window keeps its booking, as fixed variables): 1) with costly items locked, 2) if those locks provably
    # cannot hold, without them. If neither answers: 3) the whole trip with costly items locked (lock-first:
    # minimises change), with more time if it ran out; 4) only if the locks provably cannot all hold, let the
    # solver rework the costly items too.
    out = None
    if window is not None:
        out = solve(True, time_limit, local=True)
        if out.itinerary is None and out.status == "INFEASIBLE" and costly:
            out = solve(False, time_limit, local=True)
    if out is None or out.itinerary is None:
        out = solve(True, time_limit)
    if out.itinerary is None and out.status == "UNKNOWN":  # not solved yet is not infeasible: more time
        out = solve(True, time_limit * 3)
    if out.itinerary is None and out.status == "INFEASIBLE" and costly:  # proven: the locks cannot all hold
        out = solve(False, time_limit * 3)
    if out.itinerary is None:
        return RepairOutcome("infeasible" if out.status == "INFEASIBLE" else "unknown", None, out.seconds, spec2, [])
    proposal = build_proposal(itn, out.itinerary, pen)
    with stage("comparison_wait"):  # the naive re-plan runs alongside; this is only the extra wait for it
        policies = compare_policies(itn, proposal, pen, naive_future.result().itinerary)
    pool.shutdown()
    return RepairOutcome("ok", proposal, out.seconds, spec2, policies)


def compare_policies(itn: Itinerary, proposal: RepairProposal, pen: dict[str, int],
                     naive: Itinerary | None) -> list[PolicyOutcome]:
    """Surely repair vs "cancel and refund" vs a naive re-plan from scratch (all on the same disruption)."""
    old = _ids(itn)
    items = [i for kind in old for i in old[kind]]
    cancel_pen = sum(pen.get(i, 0) for i in items)
    results = [PolicyOutcome(name="cancel_refund", trip_retained=False, gtv_retained=0, penalties=cancel_pen,
                             extra_cost=cancel_pen, changed_items=len(items))]
    if naive is None:
        results.append(PolicyOutcome(name="naive_replan", trip_retained=False, gtv_retained=0, penalties=cancel_pen,
                                     extra_cost=cancel_pen, changed_items=len(items)))
    else:
        nb = build_proposal(itn, naive, pen)
        results.append(PolicyOutcome(name="naive_replan", trip_retained=True, gtv_retained=naive.total_cost,
                                     penalties=nb.penalties_paid, extra_cost=nb.price_delta + nb.penalties_paid,
                                     changed_items=nb.change_count))
    results.append(PolicyOutcome(name="surely_repair", trip_retained=True, gtv_retained=proposal.itinerary.total_cost,
                                 penalties=proposal.penalties_paid,
                                 extra_cost=proposal.price_delta + proposal.penalties_paid,
                                 changed_items=proposal.change_count))
    return results
