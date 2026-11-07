"""Penalty-aware repair: re-solve a booked trip after a disruption with booked items locked.

Objective (planner, mode "repair"):  total_cost + sum(cancellation penalties, evaluated against
each item's LCD at the disruption date) + w_change x changed items - w_util x utility.
Locked: items already consumed (past), and items the advisor marks "keep".
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date

from sutra_models import ChangedItem, CityRule, Frozen, Itinerary, RepairProposal, TripSpec

from sutra_solver.catalog import Catalog
from sutra_solver.disruption import Disruption, affected_items, apply_disruption
from sutra_solver.planner import RepairContext, plan
from sutra_solver.policies import item_policies
from sutra_solver.recommend import recommend
from sutra_solver.utility import Weights

DEFAULT_SLACK = 0.20  # the repaired trip may cost up to 20% above the original budget
SUBSTITUTES = 3  # extra optional cities offered when a destination is closed


class PolicyOutcome(Frozen):
    name: str  # cancel_refund | naive_replan | sutra_repair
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
    cat2 = Catalog(apply_disruption(cat.inv, d))
    affected = set(affected_items(itn, d, cat))
    waive = d.kind != "city_closed" or waive_force_majeure
    pen = _penalties(itn, cat, now, affected, waive)
    consumed_f = {leg.flight_id for leg in itn.flights if leg.dep_local.date() < now}
    consumed_h = {s.hotel_id for s in itn.stays if s.check_in < now}
    ids = _ids(itn)
    flights, hotels, acts = ids["flight"], ids["stay"], ids["activity"]
    # Items we would pay to change and that the disruption does not touch: try hard to keep them.
    costly = {i for i, p in pen.items() if p > 0 and i not in affected}
    spec2 = repair_spec(spec, d, cat2, slack)

    def context(lock_costly: bool) -> RepairContext:
        extra = costly if lock_costly else set()
        return RepairContext(
            baseline=itn, now=now, locked_flights=frozenset(consumed_f | (keep & flights) | (extra & flights)),
            locked_hotels=frozenset(consumed_h | (keep & hotels) | (extra & hotels)),
            locked_activities=frozenset(extra & acts),
            pen_flight={i: p for i, p in pen.items() if i in flights},
            pen_stay={i: p for i, p in pen.items() if i in hotels},
            pen_activity={i: p for i, p in pen.items() if i in acts})

    # Lock-first cascade: the tightly constrained problem is fast and minimises change; only if it
    # is infeasible do we let the solver also rework the items that would cost money to change.
    def solve(lock: bool, limit: float):
        return plan(spec2, cat2, "repair", time_limit=limit, weights=weights, repair=context(lock), workers=8, presolve=False)

    # The naive re-plan used for the comparison is independent of the repair: run it alongside.
    pool = ThreadPoolExecutor(max_workers=1)
    naive_future = pool.submit(plan, spec2, cat2, "cheapest", time_limit=time_limit, workers=4, presolve=False)
    out = solve(True, time_limit)
    if out.itinerary is None and out.status == "UNKNOWN":  # not solved yet is not infeasible: more time
        out = solve(True, time_limit * 3)
    if out.itinerary is None and out.status == "INFEASIBLE" and costly:  # proven: the locks cannot all hold
        out = solve(False, time_limit * 3)
    if out.itinerary is None:
        return RepairOutcome("infeasible" if out.status == "INFEASIBLE" else "unknown", None, out.seconds, spec2, [])
    proposal = build_proposal(itn, out.itinerary, pen)
    policies = compare_policies(itn, proposal, pen, naive_future.result().itinerary)
    pool.shutdown()
    return RepairOutcome("ok", proposal, out.seconds, spec2, policies)


def compare_policies(itn: Itinerary, proposal: RepairProposal, pen: dict[str, int],
                     naive: Itinerary | None) -> list[PolicyOutcome]:
    """SUTRA repair vs "cancel and refund" vs a naive re-plan from scratch (all on the same disruption)."""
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
    results.append(PolicyOutcome(name="sutra_repair", trip_retained=True, gtv_retained=proposal.itinerary.total_cost,
                                 penalties=proposal.penalties_paid,
                                 extra_cost=proposal.price_delta + proposal.penalties_paid,
                                 changed_items=proposal.change_count))
    return results
