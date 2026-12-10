"""Workspace assembly: the plan with its comparison, streamed progress, and follow-up questions.

Follow-up questions (spec 3.1, fixes F2/F3): at most two, only when the answer changes the trip, each with its measured
effect from a real solve and quick-reply chips that carry the exact Brief change. They never offer to drop a city the
traveller asked for, and they use plain words (no airport codes, no solver jargon).
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Iterator
from datetime import date
from typing import Any

from pydantic import BaseModel
from surely_models import Itinerary, Relaxation, TripSpec

from surely_solver.engine import Engine
from surely_solver.planner import CPUS
from surely_solver.product.brief import Brief, chips, money, to_spec
from surely_solver.product.compare import Comparison, compare
from surely_solver.product.diagnose import explain, relaxation_fixes
from surely_solver.product.diverse import DiverseOption, _variant, activity_floor, catalog_for, plan_diverse
from surely_solver.product.labels import Labeler
from surely_solver.utility import Weights

FOLLOWUP_MIN_SAVING = 4_000
FOLLOWUP_MIN_SHARE = 0.02


class WorkspacePlan(BaseModel):
    status: str
    brief: Brief
    spec: dict[str, Any] = {}  # the TripSpec the options were checked against (needed to register them as quotes)
    chips: list[dict[str, Any]]
    options: list[DiverseOption] = []
    comparison: Comparison | None = None
    relaxations: list[Relaxation] = []
    invalid: int = 0
    seconds: float = 0.0
    counts: dict[str, int] = {}
    note: str = ""
    synthetic: bool = True
    reason: str = ""  # when no trip fits: the plain-language reason, if the inventory shows one
    fixes: list[dict[str, Any]] = []  # one-tap brief patches: {label, patch}


class Followup(BaseModel):
    id: str
    text: str
    effect: str
    chips: list[dict[str, Any]]  # {label, patch}; patch None means "keep it as it is"


BUDGET_LADDER = (1.0, 1.5, 2.0, 3.0, 5.0, 8.0)


def diagnose(engine: Engine, spec: TripSpec, cat) -> list[Relaxation]:
    """When no single change makes a request possible, try combined ones (more nights, fewer cities, a bigger budget)
    and report the first of each family that a real solve confirms. Every figure is the solver's, none is guessed."""
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta

    n = len(spec.cities)
    nights = spec.total_nights_max or (spec.return_latest - spec.depart_earliest).days
    slack = (spec.return_latest - spec.depart_earliest).days - nights

    def with_nights(s: TripSpec, k: int) -> TripSpec:
        return s.model_copy(update={"total_nights_min": k, "total_nights_max": k,
                                    "return_latest": s.depart_earliest + timedelta(days=k + slack)})

    names = [cat.city[c.code].name for c in spec.cities]
    families: list[tuple[str, TripSpec, str]] = []
    if nights < 2 * n:
        families.append(("nights", with_nights(spec, 2 * n), f"stay {2 * n} nights (two in each city)"))
    families.append(("budget", spec, "keep the dates and cities"))
    keep = spec.cities[: max(1, min(n, 3))]
    if len(keep) < n:
        fewer = with_nights(spec.model_copy(update={"cities": keep}), max(nights, 2 * len(keep)))
        families.append(("cities", fewer, f"visit only {', '.join(names[: len(keep)])}"
                         + (f" for {max(nights, 2 * len(keep))} nights" if max(nights, 2 * len(keep)) != nights else "")))
    if spec.min_stars > 3:
        families.append(("stars", spec.model_copy(update={"min_stars": 3}), "accept 3★ hotels"))
    trials = [(fam, label, mult, base.model_copy(update={"budget": int(spec.budget * mult)}))
              for fam, base, label in families for mult in BUDGET_LADDER if not (fam == "budget" and mult == 1.0)]

    def solve(t):
        return _variant(t[3], cat, Weights(), "cheapest", limit=0.5, workers=2, prune=True, floor=0).itinerary

    with ThreadPoolExecutor(max_workers=min(4, CPUS)) as pool:
        got = list(pool.map(solve, trials))
    out: list[Relaxation] = []
    seen: set[str] = set()
    for (fam, label, mult, _spec), itn in zip(trials, got):
        if itn is None or fam in seen:
            continue
        seen.add(fam)
        budget = -(-itn.total_cost // 10_000) * 10_000
        extra = f" and raise the budget to about ₹{budget:,}" if mult > 1.0 and budget > spec.budget else ""
        out.append(Relaxation(label=f"{label}{extra}", feasible=True, min_cost=itn.total_cost, saving=None))
    return sorted(out, key=lambda r: r.min_cost or 0)[:4]


def plan_workspace(engine: Engine, lab: Labeler, brief: Brief, *, today: date, emit=None) -> WorkspacePlan:
    cat = catalog_for(engine.cat, brief)
    spec = to_spec(brief, cat)
    day_caps = {d: 1 for d in brief.light_days} | {d: 0 for d in brief.rest_days}
    res = plan_diverse(engine, spec, cat=cat, day_caps=day_caps, emit=emit, pins=brief.pin_days)
    names = {c.code: c.name for c in engine.cat.inv.cities}
    relaxations = [r for r in res.relaxations if not r.label.startswith(("skip", "drop"))]
    if res.status == "infeasible" and not any(r.feasible for r in relaxations):
        relaxations = diagnose(engine, spec, cat)  # impossible even with any single change: look for combined ones
    out = WorkspacePlan(status=res.status, brief=brief, spec=spec.model_dump(mode="json"), chips=chips(brief, names), options=res.options,
                        relaxations=relaxations,
                        invalid=res.invalid, seconds=res.seconds, counts=res.counts, note=res.note)
    if res.status != "ok" and not res.options:
        reason, fixes = explain(brief, engine.cat)
        out = out.model_copy(update={"reason": reason, "fixes": fixes or relaxation_fixes(brief, relaxations)})
    if res.options:
        out = out.model_copy(update={"comparison": compare([(o.itinerary, o.differs) for o in res.options], brief, cat, lab, today=today)})
    return out


def stream_plan(engine: Engine, lab: Labeler, brief: Brief, *, today: date) -> Iterator[dict[str, Any]]:
    """Progress events while the plan is solved, then the result. Every number in a message is a real count."""
    q: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def work() -> None:
        try:
            result = plan_workspace(engine, lab, brief, today=today, emit=q.put)
            q.put({"stage": "result", "result": result.model_dump(mode="json")})
        except Exception as exc:  # noqa: BLE001 - reported to the client as an error event, never swallowed
            q.put({"stage": "error", "message": f"Planning failed: {exc}"})
        finally:
            q.put(None)

    threading.Thread(target=work, daemon=True).start()
    while (event := q.get()) is not None:
        yield event


def followups(engine: Engine, lab: Labeler, brief: Brief, cheapest_total: int) -> list[Followup]:
    from concurrent.futures import ThreadPoolExecutor

    cat = catalog_for(engine.cat, brief)
    base_spec = to_spec(brief, cat)
    floor = activity_floor(base_spec)
    tries: list[tuple[str, Any, dict[str, Any], str, str]] = []
    if brief.flex_days == 0:
        tries.append(("dates", base_spec.model_copy(update={
            "depart_earliest": date.fromordinal(base_spec.depart_earliest.toordinal() - 2),
            "return_latest": date.fromordinal(base_spec.return_latest.toordinal() + 2)}),
            {"flex_days": 2}, "Could your dates move by up to 2 days?", "Yes, up to 2 days"))
    if brief.min_stars >= 4:
        tries.append(("hotels", base_spec.model_copy(update={"min_stars": brief.min_stars - 1}),
                      {"min_stars": brief.min_stars - 1}, f"Would {brief.min_stars - 1}★ hotels be fine?", f"Yes, {brief.min_stars - 1}★ is fine"))
    if brief.pace != "relaxed":
        tries.append(("pace", base_spec.model_copy(update={"pace": "relaxed"}), {"pace": "relaxed"},
                      "Would you like a slower pace, with fewer activities each day?", "Yes, slower"))

    def probe(t: tuple[str, Any, dict[str, Any], str, str]) -> Itinerary | None:
        return _variant(t[1], cat, Weights(), "cheapest", limit=0.6, workers=2, prune=True, floor=floor).itinerary

    with ThreadPoolExecutor(max_workers=min(3, CPUS)) as pool:
        got = list(pool.map(probe, tries))
    out: list[Followup] = []
    for (key, _spec, patch, question, yes), itn in zip(tries, got):
        if itn is None:
            continue
        saving = cheapest_total - itn.total_cost
        if saving >= max(FOLLOWUP_MIN_SAVING, FOLLOWUP_MIN_SHARE * cheapest_total):
            out.append(Followup(id=key, text=f"{question} The cheapest trip would cost about {money(saving)} less.",
                                effect=f"saves about {money(saving)}",
                                chips=[{"label": yes, "patch": patch}, {"label": "No, keep it as it is", "patch": None}]))
    out.sort(key=lambda f: -int("".join(ch for ch in f.effect if ch.isdigit()) or 0))
    return out[:2]
