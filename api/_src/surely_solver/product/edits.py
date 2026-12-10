"""Edits (spec 3.1 and 3.3): any change to the brief is a minimal-change re-solve with a diff and a confirmation.

The same function serves a chip edit in the Trip Brief card and a plain-language edit in chat. The new trip is solved
starting from the current one with every change priced (the repair objective with no locks), is proved by the
independent checker, and is compared item by item with the current trip. Nothing is applied until the traveller confirms.
"""

from __future__ import annotations

import copy
import time
from datetime import date
from typing import Any

from pydantic import BaseModel
from surely_models import Itinerary, Relaxation

from surely_solver.catalog import Catalog
from surely_solver.engine import Engine
from surely_solver.planner import CPUS, RepairContext
from surely_solver.product.brief import Brief, to_spec
from surely_solver.product.diagnose import explain, relaxation_fixes
from surely_solver.product.diverse import _variant, activity_floor, catalog_for
from surely_solver.product.labels import Labeler
from surely_solver.relax import probe
from surely_solver.utility import Weights


class DiffLine(BaseModel):
    kind: str  # kept | changed | added | removed
    group: str  # flight | stay | activity
    text: str
    amount_delta: int = 0


class EditResult(BaseModel):
    status: str  # ok | infeasible | unknown
    brief: Brief
    itinerary: Itinerary | None = None
    lines: list[DiffLine] = []
    kept: int = 0
    changed: int = 0
    added: int = 0
    removed: int = 0
    cost_before: int = 0
    cost_after: int = 0
    delta: int = 0
    checks_passed: int = 0
    checks_total: int = 0
    seconds: float = 0.0
    note: str = ""
    relaxations: list[Relaxation] = []
    fixes: list[dict[str, Any]] = []  # one-tap brief patches that are known to work or worth trying: {label, patch}


def _when(dt) -> str:
    return f"{dt.day} {dt:%b} {dt:%H:%M}"


def diff_itineraries(old: Itinerary, new: Itinerary, cat: Catalog, lab: Labeler) -> list[DiffLine]:
    lines: list[DiffLine] = []
    city = lab.city_name
    old_f, new_f = {g.flight_id: g for g in old.flights}, {g.flight_id: g for g in new.flights}
    lines.append(DiffLine(kind="kept", group="flight", text=f"{len(old_f.keys() & new_f.keys())} flights unchanged"))
    gone = [old_f[i] for i in old_f.keys() - new_f.keys()]
    came = [new_f[i] for i in new_f.keys() - old_f.keys()]
    for g in list(gone):
        mate = next((n for n in came if (n.origin, n.dest) == (g.origin, g.dest)), None)
        if mate:
            came.remove(mate), gone.remove(g)
            lines.append(DiffLine(kind="changed", group="flight", amount_delta=(mate.price_per_pax - g.price_per_pax) * new.travellers,
                                  text=f"{city(g.origin)} → {city(g.dest)} moves from {_when(g.dep_local)} to {_when(mate.dep_local)}"))
    for g in gone:
        lines.append(DiffLine(kind="removed", group="flight", amount_delta=-g.price_per_pax * old.travellers,
                              text=f"Removed flight {city(g.origin)} → {city(g.dest)} on {_when(g.dep_local)}"))
    for g in came:
        lines.append(DiffLine(kind="added", group="flight", amount_delta=g.price_per_pax * new.travellers,
                              text=f"Added flight {city(g.origin)} → {city(g.dest)} on {_when(g.dep_local)}"))

    old_s, new_s = {s.city: s for s in old.stays}, {s.city: s for s in new.stays}
    for c in sorted(old_s.keys() | new_s.keys(), key=lambda x: (old_s.get(x) or new_s[x]).check_in):
        a, b = old_s.get(c), new_s.get(c)
        if a and b and (a.hotel_id, a.check_in, a.check_out) == (b.hotel_id, b.check_in, b.check_out):
            lines.append(DiffLine(kind="kept", group="stay", text=f"{city(c)}: {lab.hotel_name(a.hotel_id)}, {(a.check_out - a.check_in).days} nights"))
        elif a and b:
            lines.append(DiffLine(kind="changed", group="stay", amount_delta=b.total - a.total,
                                  text=f"{city(c)}: {lab.hotel_name(a.hotel_id)}, {(a.check_out - a.check_in).days} nights → "
                                       f"{lab.hotel_name(b.hotel_id)}, {(b.check_out - b.check_in).days} nights"))
        elif a:
            lines.append(DiffLine(kind="removed", group="stay", amount_delta=-a.total, text=f"Dropped {city(c)} ({(a.check_out - a.check_in).days} nights)"))
        else:
            lines.append(DiffLine(kind="added", group="stay", amount_delta=b.total, text=f"Added {city(c)}, {(b.check_out - b.check_in).days} nights at {lab.hotel_name(b.hotel_id)}"))

    old_a, new_a = {a.activity_id: a for a in old.activities}, {a.activity_id: a for a in new.activities}
    same = [i for i in old_a if i in new_a and old_a[i].start_local == new_a[i].start_local]
    lines.append(DiffLine(kind="kept", group="activity", text=f"{len(same)} activities unchanged"))
    for i in old_a.keys() & new_a.keys():
        if i not in same:
            lines.append(DiffLine(kind="changed", group="activity",
                                  text=f"{lab.activity_name(i)} moves from {_when(old_a[i].start_local)} to {_when(new_a[i].start_local)}"))
    for i in old_a.keys() - new_a.keys():
        lines.append(DiffLine(kind="removed", group="activity", amount_delta=-old_a[i].price_per_pax * old.travellers,
                              text=f"Removed {lab.activity_name(i)} ({old_a[i].day.day} {old_a[i].day:%b})"))
    for i in new_a.keys() - old_a.keys():
        lines.append(DiffLine(kind="added", group="activity", amount_delta=new_a[i].price_per_pax * new.travellers,
                              text=f"Added {lab.activity_name(i)} ({new_a[i].day.day} {new_a[i].day:%b})"))
    return lines


def _tally(lines: list[DiffLine]) -> tuple[int, int, int, int]:
    def n(kind: str) -> int:
        return sum(1 for ln in lines if ln.kind == kind)
    kept = 0
    for ln in lines:
        if ln.kind == "kept":
            kept += int(ln.text.split()[0]) if ln.text.endswith("unchanged") else 1
    return kept, n("changed"), n("added"), n("removed")


EDIT_WEIGHTS = Weights(change_rupees=15_000)  # an edit should not swap a hotel for a few thousand rupees


def apply_brief_change(engine: Engine, new_brief: Brief, current: Itinerary | None, *, today: date, lab: Labeler,
                       time_limit: float = 1.2, weights: Weights = EDIT_WEIGHTS, keep_current: bool = False) -> EditResult:
    """`keep_current` searches without pruning, so every hotel and flight of the current trip stays a candidate to keep."""
    started = time.perf_counter()
    cat = catalog_for(engine.cat, new_brief)
    spec = to_spec(new_brief, cat)
    day_caps = {d: 1 for d in new_brief.light_days} | {d: 0 for d in new_brief.rest_days}
    rp = RepairContext(baseline=current, now=today) if current is not None else None
    mode = "repair" if rp else "utility"
    floor = activity_floor(spec)
    out = None
    steps = ((False, time_limit * 3),) if keep_current and current is not None else ((True, time_limit), (False, time_limit * 3))
    for prune, limit in steps:
        for fl in (floor, 0):
            out = _variant(spec, cat, weights, mode, day_caps=day_caps, limit=limit, workers=CPUS, prune=prune,
                           floor=fl, repair=rp, pins=new_brief.pin_days)
            if out.itinerary is not None:
                break
        if out is not None and out.itinerary is not None:
            break
    if out is None or out.itinerary is None:
        proven = out is not None and out.status == "INFEASIBLE"
        reason, fixes = explain(new_brief, engine.cat)
        relax = [] if reason else ([r for r in probe(spec, cat) if not r.label.startswith(("skip", "drop"))] if proven else [])
        fixes = fixes or relaxation_fixes(new_brief, relax)
        added = [c for c in new_brief.cities if current is not None and c.code not in {s.city for s in current.stays}]
        if not reason and added and len(added) < len(new_brief.cities):
            names = ", ".join(engine.cat.city[c.code].name for c in added if c.code in engine.cat.city)
            others = [c.model_dump() for c in new_brief.cities if c not in added]
            reason = (f"no valid trip fits {names} together with the rest of this trip in {new_brief.nights} nights "
                      f"(flights, connections, nights per city or budget).")
            fixes = [*fixes, {"label": f"Keep the trip without {names}", "patch": {"cities": others}}]
        return EditResult(status="infeasible" if proven or reason else "unknown", brief=new_brief, relaxations=relax,
                          fixes=fixes, cost_before=current.total_cost if current else 0,
                          seconds=round(time.perf_counter() - started, 3),
                          note=(f"That change cannot be made: {reason}" if reason
                                else "That change cannot be made without breaking a rule." if proven
                                else "I could not settle on a trip for that change within the time limit."))
    eng = copy.copy(engine)
    eng.cat = cat
    proved = eng.prove(out.itinerary.model_copy(update={"label": current.label if current else "best_experience"}), spec)
    if not (proved.proof and proved.proof.passed):
        return EditResult(status="unknown", brief=new_brief, seconds=round(time.perf_counter() - started, 3),
                          note="The new trip failed the independent checker and was withheld.")
    lines = diff_itineraries(current, proved, cat, lab) if current else []
    kept, changed, added, removed = _tally(lines)
    hard = [c for c in proved.proof.checks if c.id.startswith("H")]
    before = current.total_cost if current else 0
    return EditResult(status="ok", brief=new_brief, itinerary=proved, lines=lines, kept=kept, changed=changed, added=added,
                      removed=removed, cost_before=before, cost_after=proved.total_cost, delta=proved.total_cost - before,
                      checks_passed=sum(c.passed for c in hard), checks_total=len(hard),
                      seconds=round(time.perf_counter() - started, 3))
