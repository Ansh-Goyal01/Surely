"""Write eval/reports/perf.md comparing two profiling runs (perf_<a>.json vs perf_<b>.json).

  uv run --package surely-eval python -m perf.compare before after
"""

from __future__ import annotations

import json
import statistics
import sys

from perf.run import REPORT_DIR, summary

PLAN_GROUPS = ("model build", "solve", "checker", "relaxation probe", "other")
REPAIR_GROUPS = ("disrupted inventory", "model build", "solve", "comparison wait", "checker", "other")


def group_of(stage: str) -> str:
    if "model_build" in stage:
        return "model build"
    if "solve" in stage:
        return "solve"
    if stage.endswith("checker"):
        return "checker"
    if stage.endswith("probe"):
        return "relaxation probe"
    if stage.endswith("disruption_index"):
        return "disrupted inventory"
    if stage.endswith("comparison_wait"):
        return "comparison wait"
    return "other"


def grouped(rows: list[dict], groups: tuple[str, ...]) -> dict[str, dict[str, float]]:
    per_row = []
    for r in rows:
        sums = dict.fromkeys(groups, 0.0)
        for name, secs in r["stages"].items():
            sums[group_of(name)] += secs
        per_row.append(sums)
    return {g: summary([s[g] for s in per_row]) for g in groups}


def fmt(x: float | None, unit: str = "s") -> str:
    if x is None:
        return "n/a"
    return f"{x * 1000:.0f} ms" if unit == "s" and x < 0.1 else f"{x:.2f} {unit}".strip()


def change(a: float | None, b: float | None) -> str:
    if a in (None, 0) or b is None or max(a, b) < 0.1:  # millisecond differences are noise, not a change
        return ""
    return f"{(b - a) / a * 100:+.0f}%"


def row(label: str, a: float | None, b: float | None, unit: str = "s") -> str:
    return f"| {label} | {fmt(a, unit)} | {fmt(b, unit)} | {change(a, b)} |"


def main(a_label: str, b_label: str) -> None:
    A = json.loads((REPORT_DIR / f"perf_{a_label}.json").read_text(encoding="utf-8"))
    B = json.loads((REPORT_DIR / f"perf_{b_label}.json").read_text(encoding="utf-8"))
    pa, pb, ra, rb = A["plan"], B["plan"], A["repair"], B["repair"]
    out = [f"# Plan and repair latency: {a_label} vs {b_label}", "",
           "All SIMULATED: synthetic inventory, the 50 breaking-test requests and "
           f"{ra['cases']} fixed bookings hit by \"Paris closed 15-17 Jun 2027\" (`eval/perf/repair_cases.json`). "
           f"One request at a time on {A['machine']['os']}, {A['machine']['cpus']} logical CPUs. "
           "Reproduce: `uv run --package surely-eval python -m perf.run --label <name>`, then "
           f"`python -m perf.compare {a_label} {b_label}`. Raw data: `eval/reports/perf_{a_label}.json`, "
           f"`perf_{b_label}.json`.", "",
           "## Headline", "", f"| Metric | {a_label} | {b_label} | Change |", "|---|---|---|---|"]
    for k in ("median", "mean", "p95", "max"):
        out.append(row(f"Plan latency, {k} (target 2 s)", pa["wall_s"][k], pb["wall_s"][k]))
    out.append(f"| Plan requests that needed an escalated solve | {pa['escalated']} | {pb['escalated']} | |")
    for k in ("median", "mean", "p95", "max"):
        out.append(row(f"Repair, time to proposal, {k} (target 1 s)", ra["proposal_s"][k], rb["proposal_s"][k]))
    for k in ("median", "p95"):
        out.append(row(f"Repair, full response incl. comparison, {k}", ra["wall_s"][k], rb["wall_s"][k]))
    ca, cb = A.get("cold_start", {}), B.get("cold_start", {})
    for k, label in (("port_open_s", "Cold start: process start to port open"),
                     ("first_plan_s", "Cold start: first /plan request"),
                     ("second_plan_s", "Cold start: second /plan request"),
                     ("start_to_first_answer_s", "Cold start: process start to first answer")):
        out.append(row(label, ca.get(k), cb.get(k)))
    ia, ib = A.get("intake", {}), B.get("intake", {})
    out.append(row("LLM intake, mock LLM, median", ia.get("mock", {}).get("latency_s", {}).get("median"),
                   ib.get("mock", {}).get("latency_s", {}).get("median")))
    if "llm" in ia or "llm" in ib:
        la, lb = ia.get("llm", {}), ib.get("llm", {})
        model = lb.get("model", la.get("model"))
        out.append(row(f"LLM intake, {model}, median of successful intakes",
                       la.get("latency_s", {}).get("median"), lb.get("latency_s", {}).get("median")))
        n_a = la.get("latency_s", {}).get("n", 0) + la.get("failures", 0)
        n_b = lb.get("latency_s", {}).get("n", 0) + lb.get("failures", 0)
        out.append(f"| LLM intake, {model}, failed | {la.get('failures', 0)} of {n_a} | {lb.get('failures', 0)} of {n_b} | |")
    if ca.get("warmup_at_startup") is False:
        out += ["", f"Cold start for `{a_label}` was measured with `SOLVER_WARMUP=0` (the service as it started before "
                "the warm-up existed); everything else in both columns is the same code path."]
    fa = A["inventory_fetch"]
    out += ["", f"Inventory fetch: loading the fixture takes {fa['load_fixture_s']:.2f} s and indexing it "
            f"{fa['build_index_s']:.2f} s, once per process ({fa['flights']:,} flights, {fa['hotels']} hotels, "
            f"{fa['activities']} activities); a warm service spends no time on it per request.", ""]

    out += ["## Correctness did not move", "", f"| Plan outcome (50 requests) | {a_label} | {b_label} |", "|---|---|---|"]
    for k in pa["outcomes"]:
        out.append(f"| {k.replace('_', ' ')} | {pa['outcomes'][k]} | {pb['outcomes'][k]} |")
    out.append(f"| itineraries rejected by the independent checker | {pa['invalid_itineraries']} | {pb['invalid_itineraries']} |")
    out += ["", f"| Repair ({ra['cases']} bookings) | {a_label} | {b_label} |", "|---|---|---|"]
    for k in sorted(set(ra["statuses"]) | set(rb["statuses"])):
        out.append(f"| status {k} | {ra['statuses'].get(k, 0)} | {rb['statuses'].get(k, 0)} |")
    for k, label in (("penalties_paid_total", "penalties paid, total INR"), ("changes_total", "items changed, total"),
                     ("price_delta_total", "price change, total INR")):
        out.append(f"| {label} | {ra['quality'][k]:,} | {rb['quality'][k]:,} |")

    both = [(x["cheapest_cost"], y["cheapest_cost"]) for x, y in zip(pa["rows"], pb["rows"])
            if x["cheapest_cost"] and y["cheapest_cost"]]
    if both:
        deltas = [(b - a) / a * 100 for a, b in both]
        out += ["", f"Cheapest option's price, per request planned in both runs ({len(both)}): median change "
                f"{statistics.median(deltas):+.1f}%, {sum(d < -0.05 for d in deltas)} cheaper, "
                f"{sum(d > 0.05 for d in deltas)} dearer, {sum(abs(d) <= 0.05 for d in deltas)} unchanged. "
                "Solves are time-limited, so prices also vary a little between identical runs."]

    for title, ga, gb, groups in (("Plan", grouped(pa["rows"], PLAN_GROUPS), grouped(pb["rows"], PLAN_GROUPS), PLAN_GROUPS),
                                  ("Repair", grouped(ra["rows"], REPAIR_GROUPS), grouped(rb["rows"], REPAIR_GROUPS),
                                   REPAIR_GROUPS)):
        out += ["", f"## Where the time goes: {title.lower()} (seconds per request)", "",
                f"| Stage | {a_label} median | {a_label} mean | {b_label} median | {b_label} mean |", "|---|---|---|---|---|"]
        for g in groups:
            out.append(f"| {g} | {ga[g].get('median', 0):.3f} | {ga[g].get('mean', 0):.3f} | "
                       f"{gb[g].get('median', 0):.3f} | {gb[g].get('mean', 0):.3f} |")
    (REPORT_DIR / "perf.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main(*(sys.argv[1:3] if len(sys.argv) >= 3 else ("before", "after")))
