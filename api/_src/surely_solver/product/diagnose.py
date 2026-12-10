"""Why a request has no valid trip, in plain words, and one-tap fixes (brief patches) that do work.

The solver proves infeasibility; this module names the most likely reason from the inventory itself: dates outside
the inventory window, a city that cannot be reached or left the same day (the inventory has no overnight flights),
or cities with no flight between them. Each fix is a patch to the Trip Brief that the planner then re-solves and
proves as usual, so a fix is never applied unchecked.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from surely_models import Relaxation

from surely_solver.catalog import Catalog
from surely_solver.product.brief import Brief, money


def _d(x: date) -> str:
    return f"{x.day} {x:%B %Y}"


def _legs(cat: Catalog) -> dict[tuple[str, str], list[tuple[datetime, datetime]]]:
    cached = getattr(cat, "_diagnose_legs", None)
    if cached is None:
        cached = {}
        for f in cat.inv.flights:
            cached.setdefault((f.origin, f.dest), []).append((f.dep_local, f.arr_local))
        try:
            cat._diagnose_legs = cached  # type: ignore[attr-defined]
        except AttributeError:
            pass
    return cached


def can_fly(cat: Catalog, a: str, b: str) -> bool:
    """A direct flight, or a same-day connection through a hub that respects its minimum connection time."""
    legs = _legs(cat)
    if legs.get((a, b)):
        return True
    for h in cat.hubs - {a, b}:
        first, second = legs.get((a, h)), legs.get((h, b))
        if not first or not second:
            continue
        mct = timedelta(minutes=cat.city[h].mct_minutes)
        for _dep, arr in first:
            if any(d2.date() == arr.date() and d2 >= arr + mct for d2, _ in second):
                return True
    return False


def _name(cat: Catalog, code: str) -> str:
    return cat.city[code].name if code in cat.city else code


def explain(brief: Brief, cat: Catalog) -> tuple[str, list[dict[str, Any]]]:
    """(reason, fixes) for a request the solver could not satisfy; ("", []) when nothing structural is wrong."""
    inv = cat.inv
    start, end = inv.window_start, inv.window_end
    back = brief.depart + timedelta(days=brief.nights)
    fixes: list[dict[str, Any]] = []
    if brief.depart < start or back > end:
        span = f"{start.day} to {_d(end)}" if (start.month, start.year) == (end.month, end.year) else f"{_d(start)} to {_d(end)}"
        reason = (f"Surely's synthetic inventory has flights and hotels from {span} only. "
                  f"Leaving on {_d(brief.depart)} for {brief.nights} nights would bring you home on {_d(back)}.")
        latest = end - timedelta(days=brief.nights)
        if latest >= start:
            leave = min(max(brief.depart, start), latest)
            fixes.append({"label": f"Leave on {leave.day} {leave:%b}", "patch": {"depart": leave.isoformat(), "flex_days": 0}})
        if start <= brief.depart < end:
            fit = (end - brief.depart).days
            if fit >= max(1, len(brief.cities)):
                fixes.append({"label": f"Make it {fit} nights", "patch": {"nights": fit}})
        return reason, fixes

    origin, codes = brief.origin, [c.code for c in brief.cities]
    unknown = [c for c in codes if c not in cat.city]
    if unknown:
        return f"{', '.join(unknown)} is not in Surely's inventory.", [
            {"label": f"Remove {c}", "patch": {"cities": [x.model_dump() for x in brief.cities if x.code != c]}} for c in unknown]

    for c in codes:
        rest = [x.model_dump() for x in brief.cities if x.code != c]
        if not can_fly(cat, origin, c) and not any(can_fly(cat, o, c) for o in codes if o != c):
            fixes = [{"label": f"Remove {_name(cat, c)}", "patch": {"cities": rest}}] if rest else []
            return (f"No flight in the inventory reaches {_name(cat, c)} from {_name(cat, origin)} the same day, even with "
                    f"one stop, and the inventory has no overnight flights."), fixes
        if not can_fly(cat, c, origin) and not any(can_fly(cat, c, o) and can_fly(cat, o, origin) for o in codes if o != c):
            helpers = [x.code for x in inv.cities if x.code not in (origin, *codes) and not x.hub
                       and can_fly(cat, c, x.code) and can_fly(cat, x.code, origin)]
            fixes = [{"label": f"Add {_name(cat, h)} on the way home",
                      "patch": {"cities": [*(x.model_dump() for x in brief.cities), {"code": h, "must": True}]}} for h in helpers[:2]]
            if rest:
                fixes.append({"label": f"Remove {_name(cat, c)}", "patch": {"cities": rest}})
            return (f"There is no flight home to {_name(cat, origin)} from {_name(cat, c)} that lands the same day, and the "
                    f"inventory has no overnight flights: the trip needs another stop on the way back."), fixes

    if len(codes) > 1:
        for c in codes:
            others = [o for o in codes if o != c]
            if not any(can_fly(cat, c, o) or can_fly(cat, o, c) for o in others):
                rest = [x.model_dump() for x in brief.cities if x.code != c]
                return (f"No flight in the inventory links {_name(cat, c)} with "
                        f"{' or '.join(_name(cat, o) for o in others)}, even with one stop."), [
                    {"label": f"Remove {_name(cat, c)}", "patch": {"cities": rest}}]
    return "", []


def relaxation_fixes(brief: Brief, relaxations: list[Relaxation]) -> list[dict[str, Any]]:
    """The solver-probed relaxations that are a plain brief change, as one-tap fixes with their proven price."""
    out: list[dict[str, Any]] = []
    for r in relaxations:
        if not (r.feasible and r.min_cost):
            continue
        price = f" (from {money(r.min_cost)})"
        if r.label == "budget +10%":
            out.append({"label": f"Raise the budget 10%{price}", "patch": {"budget": int(brief.budget * 1.10)}})
        elif r.label == "budget +25%":
            out.append({"label": f"Raise the budget 25%{price}", "patch": {"budget": int(brief.budget * 1.25)}})
        elif r.label.startswith("flexible by"):
            out.append({"label": f"Let the dates move 2 days{price}", "patch": {"flex_days": max(brief.flex_days, 2)}})
        elif r.label.startswith("accept ") and r.label.endswith("-star hotels"):
            stars = int(r.label.split()[1].split("-")[0])
            out.append({"label": f"Accept {stars}★ hotels{price}", "patch": {"min_stars": stars}})
        elif r.label.startswith(("skip ", "drop optional city ")):
            code = r.label.split()[-1]
            rest = [x.model_dump() for x in brief.cities if x.code != code]
            if rest:
                out.append({"label": f"Leave out {code}{price}", "patch": {"cities": rest}})
    return out[:3]
