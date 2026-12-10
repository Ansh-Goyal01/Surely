"""Write eval/reports/breaking_test.{json,md,svg} from a results dict. Pure formatting: no numbers
are computed here that are not already in `data` (honesty rule 1)."""

from __future__ import annotations

import json
from pathlib import Path

from breaking_test.scoring import OUTCOMES

BURGUNDY, ROSE, CREAM = "#722F37", "#D7A7B1", "#F8F4E7"
SERIES_COLOUR = {"surely": BURGUNDY, "llm_single": ROSE, "llm_corrected": "#B07B85"}
# what each system is called in the reports (the data keys stay as they are, so saved runs still load)
DISPLAY = {"surely": "Surely", "llm_single": "LLM only (1 attempt)", "llm_corrected": "LLM only (self-corrected)"}
LABELS = {"valid": "valid plan", "correct_infeasible": "correctly declared infeasible", "invalid": "invalid plan",
          "wrong_infeasible": "wrongly declared infeasible", "no_answer": "no answer"}


def _chart(data: dict) -> str:
    systems = {k: v for k, v in data["systems"].items() if v.get("status") != "not_run"}
    ids = sorted({cid for s in systems.values() for cid in s["violations_by_constraint"]}
                 | {f"H{i}" for i in range(1, 13)}, key=lambda c: (c[0] != "H", len(c), c))
    top = max([1, *(n for s in systems.values() for n in s["violations_by_constraint"].values())])
    w, h, left, bottom = 56 * len(ids) + 90, 360, 60, 60
    bar_w = max(6, 44 // max(1, len(systems)))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" '
           f'aria-label="Requests violating each hard constraint, by system" font-family="monospace" font-size="12">',
           f'<rect width="{w}" height="{h}" fill="{CREAM}"/>',
           f'<text x="{left}" y="22" fill="{BURGUNDY}" font-size="14">Requests violating each constraint '
           f'(of {data["requests"]}; independent checker; SIMULATED inventory)</text>',
           f'<line x1="{left}" y1="{h - bottom}" x2="{w - 10}" y2="{h - bottom}" stroke="{BURGUNDY}"/>']
    for i, cid in enumerate(ids):
        x0 = left + 12 + i * 56
        out.append(f'<text x="{x0 + 6}" y="{h - bottom + 18}" fill="{BURGUNDY}">{cid}</text>')
        for j, (name, s) in enumerate(systems.items()):
            n = s["violations_by_constraint"].get(cid, 0)
            bh = (h - bottom - 40) * n / top
            out.append(f'<rect x="{x0 + j * (bar_w + 2)}" y="{h - bottom - bh:.1f}" width="{bar_w}" height="{bh:.1f}" '
                       f'fill="{SERIES_COLOUR.get(name, BURGUNDY)}"><title>{DISPLAY.get(name, name)} {cid}: {n}</title></rect>')
    for j, name in enumerate(systems):
        out.append(f'<rect x="{left + j * 150}" y="{h - 26}" width="12" height="12" fill="{SERIES_COLOUR.get(name, BURGUNDY)}"/>'
                   f'<text x="{left + 18 + j * 150}" y="{h - 16}" fill="{BURGUNDY}">{DISPLAY.get(name, name)}</text>')
    return "\n".join([*out, "</svg>"])


def _markdown(data: dict) -> str:
    lines = [f"# Breaking test ({data['requests']} requests, seed {data['seed']}, SIMULATED inventory)", "",
             f"**Claim:** {data['claim']}", "", "| System | Model | " + " | ".join(LABELS[o] for o in OUTCOMES) + " |",
             "|---|---|" + "---|" * len(OUTCOMES)]
    for name, s in data["systems"].items():
        if s.get("status") == "not_run":
            lines.append(f"| {DISPLAY.get(name, name)} | NOT RUN: {s['reason']} |" + " |" * len(OUTCOMES))
        else:
            lines.append(f"| {DISPLAY.get(name, name)} | {s['model']} | " + " | ".join(str(s["counts"][o]) for o in OUTCOMES) + " |")
    if p := data.get("llm_partial"):
        tiers = ", ".join(f"{t}: {k}" for t, k in sorted(p["tiers"].items()))
        lines += ["", f"**Partial baseline (not a comparison):** saved {p['model']} answers for {p['requests_scored']} of "
                  f"{p['of']} requests ({tiers}). Single attempt: " + ", ".join(f"{LABELS[o]} {p['single'][o]}" for o in OUTCOMES)
                  + ". After self-correction: " + ", ".join(f"{LABELS[o]} {p['corrected'][o]}" for o in OUTCOMES) + "."]
    lines += ["", "## Surely by tier", "", "| Tier | Requests | Valid | Correctly infeasible | Invalid | Other |", "|---|---|---|---|---|---|"]
    for tier, c in data["surely_by_tier"].items():
        other = c["wrong_infeasible"] + c["no_answer"]
        lines.append(f"| {tier} | {sum(c.values())} | {c['valid']} | {c['correct_infeasible']} | {c['invalid']} | {other} |")
    lat = data["systems"]["surely"]["latency_s"]
    lines += ["", f"Surely latency (all requests, this machine): median {lat['median']} s, p95 {lat['p95']} s, max {lat['max']} s.",
              "", "Ground truth: 'feasible' = CP-SAT found a plan with a long limit; 'infeasible' = proven by CP-SAT. "
              "See docs/ASSUMPTIONS.md for limitations.", "", "![violations](breaking_test_violations.svg)"]
    return "\n".join(lines) + "\n"


def write_reports(out_dir: Path, data: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "breaking_test.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    (out_dir / "breaking_test.md").write_text(_markdown(data), encoding="utf-8")
    (out_dir / "breaking_test_violations.svg").write_text(_chart(data), encoding="utf-8")
