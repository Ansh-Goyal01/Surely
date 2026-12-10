"""Aggregate per-trip impact-simulation rows into policy totals and write the reports.

Pure formatting and arithmetic: every figure is a sum, count or percentile of the rows (honesty rule 1).
A row is one AFFECTED trip: {trip_id, original_cost, cancel_penalty, status, seconds, proposal_seconds,
policies: {cancel_refund|manual_rebook|surely_repair: {retained, gtv_retained, penalties, extra_cost, changed}}}.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

POLICIES = ("cancel_refund", "manual_rebook", "surely_repair")
LABELS = {"cancel_refund": "Cancel and refund", "manual_rebook": "Manual rebook (assumed)", "surely_repair": "Surely repair"}
BURGUNDY, ROSE, CREAM = "#722F37", "#D7A7B1", "#F8F4E7"
COLOURS = {"cancel_refund": "#B07B85", "manual_rebook": ROSE, "surely_repair": BURGUNDY}


def _pct(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return round(ordered[int(q * (len(ordered) - 1))], 3) if ordered else 0.0


def policy_totals(rows: list[dict], name: str) -> dict:
    cells = [r["policies"][name] for r in rows]
    at_risk = sum(r["original_cost"] for r in rows)
    cancel_pen = sum(r["cancel_penalty"] for r in rows)
    retained = sum(c["retained"] for c in cells)
    gtv = sum(c["gtv_retained"] for c in cells)
    pen = sum(c["penalties"] for c in cells)
    return {
        "trips_retained": retained, "pct_trips_retained": _pct(retained, len(rows)),
        "gtv_retained": gtv, "pct_gtv_retained": _pct(gtv, at_risk),
        "penalties_paid": pen, "penalties_avoided_vs_cancel": cancel_pen - pen,
        "extra_cost_to_customers": sum(c["extra_cost"] for c in cells),
        "mean_changed_items": round(statistics.fmean(c["changed"] for c in cells), 2) if cells else 0.0}


def aggregate(rows: list[dict], *, trips_total: int, unaffected: int, manual_minutes: int, scenario: dict) -> dict:
    solved = [r for r in rows if r["status"] == "ok"]
    prop = [r["proposal_seconds"] for r in solved]
    quote = [r["seconds"] for r in solved]
    return {
        "simulated": True, "scenario": scenario, "trips_total": trips_total, "trips_unaffected": unaffected,
        "trips_affected": len(rows), "gtv_at_risk": sum(r["original_cost"] for r in rows),
        "repair_statuses": {s: sum(r["status"] == s for r in rows) for s in sorted({r["status"] for r in rows})},
        "policies": {name: policy_totals(rows, name) for name in POLICIES},
        "time_to_proposal_s": {"measured": True, "median": percentile(prop, 0.5), "p95": percentile(prop, 0.95),
                               "max": percentile(prop, 1.0)},
        "time_to_valid_quote_s": {"measured": True, "median": percentile(quote, 0.5), "p95": percentile(quote, 0.95),
                                  "note": "includes the independent checker and the two comparison policies, which production would skip"},
        "manual_time_to_quote_min": {"measured": False, "assumed": manual_minutes, "assumption": "A-IMP-2"},
    }


def _chart(data: dict) -> str:
    w, h, left, bottom, top = 640, 340, 70, 70, 56
    pols = data["policies"]
    biggest = max(1, *(p["gtv_retained"] for p in pols.values()))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" font-family="monospace" font-size="12" '
           f'aria-label="Trip value retained under each policy, SIMULATED">',
           f'<rect width="{w}" height="{h}" fill="{CREAM}"/>',
           f'<text x="{left}" y="24" fill="{BURGUNDY}" font-size="14">Booked value retained after the disruption '
           f'(INR; {data["trips_affected"]} affected trips; SIMULATED)</text>',
           f'<line x1="{left}" y1="{h - bottom}" x2="{w - 20}" y2="{h - bottom}" stroke="{BURGUNDY}"/>']
    for i, name in enumerate(POLICIES):
        p = pols[name]
        bh = (h - bottom - top) * p["gtv_retained"] / biggest
        x = left + 30 + i * 180
        out.append(f'<rect x="{x}" y="{h - bottom - bh:.1f}" width="110" height="{bh:.1f}" fill="{COLOURS[name]}">'
                   f'<title>{LABELS[name]}: {p["gtv_retained"]:,} INR retained ({p["pct_gtv_retained"]}%)</title></rect>')
        out.append(f'<text x="{x}" y="{h - bottom - bh - 8:.1f}" fill="{BURGUNDY}">{p["pct_gtv_retained"]}%</text>')
        out.append(f'<text x="{x}" y="{h - bottom + 20}" fill="{BURGUNDY}">{LABELS[name]}</text>')
    return "\n".join([*out, "</svg>"])


def _markdown(data: dict) -> str:
    sc = data["scenario"]
    lines = [f"# Impact simulation ({data['trips_total']} synthetic trips, seed {sc['seed']}, SIMULATED)", "",
             f"**Claim:** {data['claim']}", "",
             f"Scenario: {sc['description']}. Detected {sc['detected_on']}.", "",
             f"Trips affected: {data['trips_affected']} of {data['trips_total']} ({data['trips_unaffected']} unaffected). "
             f"Booked value at risk: {data['gtv_at_risk']:,} INR.", "",
             "| Policy | Trips retained | Value retained | Penalties paid | Penalties avoided vs cancel | Extra cost to customers | Mean items changed |",
             "|---|---|---|---|---|---|---|"]
    for name in POLICIES:
        p = data["policies"][name]
        lines.append(f"| {LABELS[name]} | {p['trips_retained']} ({p['pct_trips_retained']}%) | {p['gtv_retained']:,} ({p['pct_gtv_retained']}%) "
                     f"| {p['penalties_paid']:,} | {p['penalties_avoided_vs_cancel']:,} | {p['extra_cost_to_customers']:,} | {p['mean_changed_items']} |")
    t, q, m = data["time_to_proposal_s"], data["time_to_valid_quote_s"], data["manual_time_to_quote_min"]
    lines += ["", f"Time to repair proposal (measured, this machine): median {t['median']} s, p95 {t['p95']} s, max {t['max']} s.",
              f"Time to a checked quote (measured, includes comparison policies): median {q['median']} s, p95 {q['p95']} s.",
              f"Manual rebook handling time: {m['assumed']} minutes per trip is an ASSUMPTION ({m['assumption']}), not a measurement.", "",
              "All inventory, prices, trips and policies here are synthetic. Assumptions: docs/ASSUMPTIONS.md.", "",
              "![value retained](impact_sim_gtv.svg)"]
    return "\n".join(lines) + "\n"


def write_reports(out_dir: Path, data: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "impact_sim.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    (out_dir / "impact_sim.md").write_text(_markdown(data), encoding="utf-8")
    (out_dir / "impact_sim_gtv.svg").write_text(_chart(data), encoding="utf-8")
