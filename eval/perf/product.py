"""Latency of the Phase 7 product layer, one request at a time, in process, warm solver (SIMULATED inventory).

  uv run --package surely-eval python -m perf.product      # writes eval/reports/perf_product.json and .md

Measures, for five fixed demo trips: the engine's own three-option plan (the pre-Phase-7 path, for reference), the
product plan (three genuinely different options, checked, compared), a chat edit with a diff, the trip bundle that fills
the tabs (day by day, costs, calendar, before-you-go, map), and discover. The engine-level before/after of the earlier
optimisations (warm solver, inventory cache, top-K pruning, parallel workers, solution hints, repair neighbourhood) is
in eval/reports/perf.md. Targets: plan 2 s at the median; every number here is measured, not estimated.
"""

from __future__ import annotations

import json
import platform
import statistics
import time
from datetime import date
from pathlib import Path

from surely_inventory.tools import load_default
from surely_solver.engine import Engine
from surely_solver.product.brief import Brief, BriefCity, to_spec
from surely_solver.product.bygo import before_you_go
from surely_solver.product.costs import breakdown, money_calendar
from surely_solver.product.dayplan import build_day_plan
from surely_solver.product.discover import discover
from surely_solver.product.edits import apply_brief_change
from surely_solver.product.labels import Labeler
from surely_solver.product.mapdata import build_map
from surely_solver.product.workspace import plan_workspace

ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2027, 5, 20)
RUNS = 3
CASES = [
    ("Rome, Florence, Barcelona, 10 nights, 2 adults, 4 lakh", ["ROM", "FLR", "BCN"], 10, 2, 400_000),
    ("Paris, Rome, 6 nights, 2 adults, 3 lakh", ["PAR", "ROM"], 6, 2, 300_000),
    ("Rome, Florence, 8 nights, 4 adults, 5 lakh", ["ROM", "FLR"], 8, 4, 500_000),
    ("Paris, Rome, Barcelona, Amsterdam, 12 nights, 2 adults, 6 lakh", ["PAR", "ROM", "BCN", "AMS"], 12, 2, 600_000),
    ("Vienna, Prague, 5 nights, 2 adults, 2.5 lakh", ["VIE", "PRG"], 5, 2, 250_000),
]


def p95(xs: list[float]) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, round(0.95 * (len(s) - 1)))]


def summary(xs: list[float]) -> dict[str, float]:
    return {"n": len(xs), "median_s": round(statistics.median(xs), 3), "p95_s": round(p95(xs), 3), "max_s": round(max(xs), 3)}


def main() -> None:
    inv = load_default()
    engine = Engine(inv)
    lab = Labeler(engine.cat)
    engine.plan(to_spec(Brief(cities=[BriefCity(code="ROM"), BriefCity(code="BCN")], nights=4, budget=2_000_000), engine.cat), relax=False)  # warm
    t_engine, t_plan, t_edit, t_bundle, t_discover = [], [], [], [], []
    for _label, cities, nights, adults, budget in CASES:
        brief = Brief(adults=adults, nights=nights, cities=[BriefCity(code=c) for c in cities], budget=budget, interests=["museums", "food"])
        spec = to_spec(brief, engine.cat)
        chosen = None
        for _ in range(RUNS):
            t = time.perf_counter()
            engine.plan(spec)
            t_engine.append(time.perf_counter() - t)
            t = time.perf_counter()
            wp = plan_workspace(engine, lab, brief, today=TODAY)
            t_plan.append(time.perf_counter() - t)
            chosen = next((o.itinerary for o in wp.options if o.itinerary.label == "best_experience"), None) or (wp.options[0].itinerary if wp.options else None)
        if chosen is None:
            continue
        for _ in range(RUNS):
            t = time.perf_counter()
            cat = engine.cat
            build_day_plan(chosen, brief, cat, lab, today=TODAY)
            breakdown(chosen, brief, cat, lab)
            money_calendar(chosen, cat, lab, TODAY)
            before_you_go(chosen, brief, cat, lab)
            build_map(chosen, cat, lab)
            t_bundle.append(time.perf_counter() - t)
        first = min(g.dep_local.date() for g in chosen.flights)
        for _ in range(RUNS):
            t = time.perf_counter()
            apply_brief_change(engine, brief.model_copy(update={"light_days": [date.fromordinal(first.toordinal() + 3)]}), chosen, today=TODAY, lab=lab)
            t_edit.append(time.perf_counter() - t)
    for _ in range(RUNS):
        t = time.perf_counter()
        discover(engine, Brief(nights=9, budget=400_000, interests=["food", "history"], food=["vegetarian"]), "europe", lab)
        t_discover.append(time.perf_counter() - t)
    result = {
        "simulated": True, "machine": platform.platform(), "cases": [c[0] for c in CASES], "runs_per_case": RUNS,
        "engine_plan_three_objectives": summary(t_engine), "product_plan_three_different_options": summary(t_plan),
        "edit_with_diff": summary(t_edit), "trip_bundle_for_the_tabs": summary(t_bundle), "discover_four_ideas": summary(t_discover),
        "target_plan_s": 2.0,
    }
    out = ROOT / "eval" / "reports"
    (out / "perf_product.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    rows = [("Engine plan (3 objectives, reference)", result["engine_plan_three_objectives"]),
            ("Product plan (3 different options, checked, compared)", result["product_plan_three_different_options"]),
            ("Edit with diff", result["edit_with_diff"]), ("Trip bundle (day by day, costs, calendar, before you go, map)", result["trip_bundle_for_the_tabs"]),
            ("Discover (4 priced ideas)", result["discover_four_ideas"])]
    md = ["# Product layer latency (SIMULATED inventory, warm solver, one request at a time)", "",
          f"Machine: {result['machine']}. {len(CASES)} fixed trips x {RUNS} runs. Reproduce: `uv run --package surely-eval python -m perf.product`.", "",
          "| Step | n | median | p95 | max |", "|---|---|---|---|---|"]
    md += [f"| {name} | {s['n']} | {s['median_s']} s | {s['p95_s']} s | {s['max_s']} s |" for name, s in rows]
    md += ["", f"Plan target: {result['target_plan_s']} s at the median. The engine-level before and after of the earlier optimisations is in `perf.md`."]
    (out / "perf_product.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
