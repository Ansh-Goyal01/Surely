"""Day-plan edits (B-005): lock, swap and move one activity.

Each is expressed as a change to the Brief and solved by `apply_brief_change`, so it is a minimal-change re-solve,
proved by the independent checker, shown as a diff and applied only when the traveller confirms:

- lock   -> the activity becomes a must-do, so no later change can drop it
- unlock -> the must-do is released
- swap   -> the old activity is never offered again and the chosen one becomes a must-do
- move   -> the activity is pinned to one day (and kept), the solver rearranges around it

Nothing here decides prices, times or availability; the solver and checker do.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.engine import Engine
from surely_solver.product.brief import Brief, MustDo
from surely_solver.product.edits import EditResult, apply_brief_change
from surely_solver.product.labels import Labeler
from surely_solver.utility import Weights

MAX_ALTERNATIVES = 8
# Changing one activity must not quietly swap a hotel or flight to save a few thousand rupees: any other change has
# to be worth more than this (still far below the cost of an actually necessary change).
DAY_EDIT_WEIGHTS = Weights(change_rupees=60_000)


class DayEdit(BaseModel):
    op: Literal["lock", "unlock", "swap", "move"]
    activity_id: str
    to_activity_id: str | None = None  # swap
    to_date: date | None = None  # move


class Alternative(BaseModel):
    activity_id: str
    name: str
    tag: str
    price: int  # per person, synthetic
    duration_min: int
    same_kind: bool  # same kind of experience as the one it would replace
    real_name: bool
    source: dict[str, str] | None = None


def _refuse(brief: Brief, current: Itinerary, note: str, status: str = "unknown") -> EditResult:
    return EditResult(status=status, brief=brief, cost_before=current.total_cost, note=note)


def alternatives(cat: Catalog, lab: Labeler, brief: Brief, itn: Itinerary, activity_id: str) -> list[Alternative]:
    """Other activities in the same city that are not already in the trip and were not swapped out, like-for-like first."""
    old = cat.activity.get(activity_id)
    if old is None:
        return []
    taken = {a.activity_id for a in itn.activities} | set(brief.avoid_activities)
    out = []
    for a in cat.activities_by_city[old.city]:
        if a.id in taken:
            continue
        label = lab.activity(a.id)
        out.append(Alternative(
            activity_id=a.id, name=label.name, tag=a.tag, price=a.price, duration_min=a.duration_min,
            same_kind=a.tag == old.tag, real_name=label.real,
            source={"name": label.source_name, "url": label.source_url} if label.real else None))
    out.sort(key=lambda x: (not x.same_kind, x.price, x.activity_id))
    return out[:MAX_ALTERNATIVES]


def movable_days(cat: Catalog, brief: Brief, itn: Itinerary, activity_id: str) -> list[date]:
    """Days the activity could go to: the traveller is in its city, it is open that weekday, and it is not a rest day."""
    act = cat.activity.get(activity_id)
    if act is None:
        return []
    current = next((a.day for a in itn.activities if a.activity_id == activity_id), None)
    days: set[date] = set()
    for s in itn.stays:
        if s.city != act.city:
            continue
        for i in range((s.check_out - s.check_in).days + 1):
            days.add(s.check_in + timedelta(days=i))
    return sorted(d for d in days if d != current and d.weekday() in act.open_weekdays and d not in brief.rest_days)


def _without(brief: Brief, activity_id: str) -> list[MustDo]:
    return [m for m in brief.must_do if m.activity_id != activity_id]


def _locked(must_do: list[MustDo], activity_id: str, lab: Labeler) -> list[MustDo]:
    kept = [m for m in must_do if m.activity_id != activity_id]
    return [*kept, MustDo(activity_id=activity_id, label=lab.activity_name(activity_id))]


def apply_day_edit(engine: Engine, brief: Brief, itn: Itinerary, edit: DayEdit, *, today: date, lab: Labeler) -> EditResult:
    cat = engine.cat
    if edit.activity_id not in cat.activity:
        return _refuse(brief, itn, "I could not find that activity in this trip.")
    pins = {k: v for k, v in brief.pin_days.items() if k != edit.activity_id}
    if edit.op == "lock":
        new = brief.model_copy(update={"must_do": _locked(brief.must_do, edit.activity_id, lab)})
    elif edit.op == "unlock":
        new = brief.model_copy(update={"must_do": _without(brief, edit.activity_id), "pin_days": pins})
    elif edit.op == "swap":
        target = edit.to_activity_id
        if target is None or target not in cat.activity or cat.activity[target].city != cat.activity[edit.activity_id].city:
            return _refuse(brief, itn, "Pick another activity in the same city to swap in.")
        new = brief.model_copy(update={
            "avoid_activities": sorted({*brief.avoid_activities, edit.activity_id} - {target}),
            "must_do": _locked(_without(brief, edit.activity_id), target, lab),
            "pin_days": pins})
    else:
        if edit.to_date is None:
            return _refuse(brief, itn, "Pick the day to move it to.")
        new = brief.model_copy(update={"must_do": _locked(brief.must_do, edit.activity_id, lab),
                                       "pin_days": {**pins, edit.activity_id: edit.to_date}})
    res = apply_brief_change(engine, new, itn, today=today, lab=lab, weights=DAY_EDIT_WEIGHTS, keep_current=True)
    if res.status != "ok" and edit.op in ("swap", "move"):
        what = "swapped in" if edit.op == "swap" else "moved to that day"
        res = res.model_copy(update={"note": f"That activity cannot be {what} without breaking a rule (opening hours, "
                                             "the day's other plans or the budget). Nothing was changed."})
    return res
