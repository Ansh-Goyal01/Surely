"""Run the breaking test.

  uv run --package surely-eval python -m breaking_test.run                 # Surely (+ baseline if configured)
  uv run --package surely-eval python -m breaking_test.run --regenerate    # redraw the 50 requests
  uv run --package surely-eval python -m breaking_test.run --surely-only
  uv run --package surely-eval python -m breaking_test.run --resume --baseline-only   # one more day of free quota

The LLM-only baseline runs only when .env holds LLM_PROVIDER/LLM_MODEL/LLM_API_KEY. Otherwise
it is reported as NOT RUN: no baseline number is ever invented. When a daily quota runs out the run
stops, keeps every finished answer, and reports them as partial; scripts\baseline.ps1 wraps this.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections import defaultdict
from pathlib import Path

import ortools
from surely_checker import Checker
from surely_inventory.tools import load_default
from surely_solver.engine import Engine

from breaking_test.baseline import partial_summary, rescore_saved, run_baseline
from breaking_test.llm import LLM, QuotaExhausted, config_from_env
from breaking_test.report import write_reports
from breaking_test.requests import (REQUESTS_PATH, SEED, Request, apply_injections, generate, load_requests,
                                    save_requests)
from breaking_test.scoring import (Verdict, counts, verdict_for_declared_infeasible, verdict_for_plan,
                                   violations_by_constraint)

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "eval" / "reports"
RUNS_DIR = REPORT_DIR / "breaking_test_runs"


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def run_surely(req: Request, engine: Engine) -> tuple[Verdict, float, int | None, bool]:
    started = time.perf_counter()
    resp = engine.plan(req.spec)
    latency = time.perf_counter() - started
    if resp.status == "ok":
        checker = Checker(engine.inv)  # a fresh checker re-judges every plan the engine returned
        verdicts = [verdict_for_plan(checker, itn, req.spec) for itn in resp.itineraries]
        bad = next((v for v in verdicts if v.outcome != "valid"), None)
        return (bad or Verdict("valid")), latency, min(i.total_cost for i in resp.itineraries), resp.escalated
    if resp.status == "infeasible":
        return verdict_for_declared_infeasible(req.expected, resp.note), latency, None, resp.escalated
    return Verdict("no_answer", [], resp.note), latency, None, resp.escalated


def summarise(verdicts: list[Verdict], model: str, extra: dict | None = None) -> dict:
    return {"model": model, "counts": counts(verdicts), "violations_by_constraint": violations_by_constraint(verdicts),
            **(extra or {})}


SURELY_FIELDS = ("id", "tier", "expected", "surely", "surely_failed", "surely_cheapest_cost", "surely_latency_s",
                "surely_escalated")


def run_surely_all(reqs: list[Request], engine_for) -> tuple[list[dict], dict, dict]:
    rows, verdicts, latencies, escalations = [], [], [], 0
    by_tier: dict[str, list[Verdict]] = defaultdict(list)
    for req in reqs:
        verdict, latency, cost, escalated = run_surely(req, engine_for(req))
        escalations += escalated
        verdicts.append(verdict)
        latencies.append(latency)
        by_tier[req.tier].append(verdict)
        rows.append(dict(zip(SURELY_FIELDS, (req.id, req.tier, req.expected, verdict.outcome, verdict.failed_ids, cost,
                                            round(latency, 2), escalated))))
        print(f"{req.id} {req.tier:>2} expected={req.expected:<10} surely={verdict.outcome:<18} {latency:5.2f}s")
    sorted_lat = sorted(latencies)
    systems = {"surely": summarise(verdicts, f"OR-Tools CP-SAT {ortools.__version__} + independent checker", {
        "escalated_requests": escalations,
        "latency_s": {"median": round(statistics.median(latencies), 2),
                      "p95": round(sorted_lat[int(0.95 * (len(sorted_lat) - 1))], 2), "max": round(max(latencies), 2)}})}
    return rows, systems, {t: counts(v) for t, v in by_tier.items()}


def load_saved_surely(reqs: list[Request]) -> tuple[list[dict], dict, dict]:
    """Surely's side of the last saved report (--baseline-only), so advancing the baseline over several days of free
    quota does not re-run Surely each day and quietly replace its saved result with a new one."""
    saved = json.loads((REPORT_DIR / "breaking_test.json").read_text(encoding="utf-8"))
    if [r["id"] for r in saved["per_request"]] != [r.id for r in reqs]:
        raise SystemExit("the saved report is for different requests; run once without --baseline-only")
    rows = [{k: r[k] for k in SURELY_FIELDS if k in r} for r in saved["per_request"]]
    return rows, {"surely": saved["systems"]["surely"]}, saved["surely_by_tier"]


def saved_partial(reqs: list[Request], engine_for, model: str) -> dict | None:
    """Re-score the transcripts earlier runs saved for this model (no API calls)."""
    scored = [(req.tier, res) for req in reqs if (res := rescore_saved(
        req, Checker(engine_for(req).inv), RUNS_DIR / f"{req.id}.json", model)) is not None]
    return partial_summary(scored, model, total=len(reqs))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--regenerate", action="store_true")
    parser.add_argument("--surely-only", action="store_true")
    parser.add_argument("--baseline-only", action="store_true",
                        help="keep Surely's results from the saved report and only advance the LLM baseline")
    parser.add_argument("--resume", action="store_true",
                        help="re-score baseline transcripts already saved for this model instead of calling it again")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

    if args.regenerate or not REQUESTS_PATH.exists():
        print("generating 50 requests (CP-SAT decides ground truth; takes a few minutes)...")
        save_requests(generate())
    reqs = load_requests()
    inv = load_default()
    engines: dict[str, Engine] = {"": Engine(inv)}

    def engine_for(req: Request) -> Engine:
        key = repr(req.injections)
        if key not in engines:
            engines[key] = Engine(apply_injections(inv, req.injections))
        return engines[key]

    if args.baseline_only:
        rows, systems, surely_by_tier = load_saved_surely(reqs)
        print("Surely results reused from the saved report (--baseline-only)")
    else:
        rows, systems, surely_by_tier = run_surely_all(reqs, engine_for)

    cfg = None if args.surely_only else config_from_env()
    partial = None

    def mark_partial(model: str, why: str) -> None:
        nonlocal partial
        partial = saved_partial(reqs, engine_for, model)
        done = partial["requests_scored"] if partial else 0
        reason = f"{model} {why} after {done} of {len(reqs)} requests (partial answers listed separately, not compared)"
        systems["llm_single"] = systems["llm_corrected"] = {"status": "not_run", "reason": reason}

    if cfg is None:
        reason = ("--surely-only" if args.surely_only else
                  "no LLM_PROVIDER/LLM_MODEL/LLM_API_KEY in .env; set them and rerun to fill the baseline")
        systems["llm_single"] = systems["llm_corrected"] = {"status": "not_run", "reason": reason}
        if (model := os.environ.get("LLM_MODEL")) and saved_partial(reqs, engine_for, model):
            mark_partial(model, "stopped")  # re-score what an interrupted run saved; no API calls
    else:
        llm, singles, corrected, tin, tout = LLM(cfg), [], [], 0, 0
        try:
            for req, row in zip(reqs, rows):
                res = run_baseline(req, engine_for(req).inv, Checker(engine_for(req).inv), llm, RUNS_DIR, args.resume)
                singles.append(res.single)
                corrected.append(res.corrected)
                tin, tout = tin + res.input_tokens, tout + res.output_tokens
                row.update({"llm_single": res.single.outcome, "llm_single_failed": res.single.failed_ids,
                            "llm_corrected": res.corrected.outcome, "llm_corrected_failed": res.corrected.failed_ids,
                            "llm_attempts": res.attempts})
                print(f"{req.id} llm single={res.single.outcome:<18} corrected={res.corrected.outcome}")
        except QuotaExhausted as exc:
            print(f"\n{exc}. Answers saved so far are kept; rerun with --resume --baseline-only after the reset.")
            mark_partial(cfg.model, "reached its daily quota")
        else:
            systems["llm_single"] = summarise(singles, cfg.model, {"input_tokens": tin, "output_tokens": tout})
            systems["llm_corrected"] = summarise(corrected, f"{cfg.model} (up to 3 self-corrections)")

    sc = systems["surely"]["counts"]
    n = len(reqs)
    claim = (f"On {n} hard synthetic requests ({sum(r.expected == 'infeasible' for r in reqs)} deliberately impossible), "
             f"Surely gave {sc['valid']} valid plans and {sc['correct_infeasible']} correct 'no valid trip' answers, "
             f"{sc['invalid']} invalid plans (independent checker, simulated inventory).")
    if systems["llm_single"].get("status") == "not_run" and partial:
        tiers = ", ".join(f"{t}: {k}" for t, k in sorted(partial["tiers"].items()))
        claim += (f" LLM-only baseline: NOT RUN to completion. An interrupted run saved {partial['model']} answers for "
                  f"{partial['requests_scored']} of {n} requests ({tiers}); {partial['single']['valid']} were valid. "
                  "Too few to compare, so no comparison is claimed.")
    elif systems["llm_single"].get("status") == "not_run":
        claim += " LLM-only baseline: NOT RUN yet (no API key configured), so no comparison is claimed."
    else:
        s, c = systems["llm_single"]["counts"], systems["llm_corrected"]["counts"]
        claim += (f" {cfg.model} alone: {s['valid']} valid, {s['correct_infeasible']} correct infeasible, {s['invalid']} invalid "
                  f"(single attempt); {c['valid']} valid, {c['invalid']} invalid with up to 3 self-corrections.")
    data = {"seed": SEED, "requests": n, "inventory": {"synthetic": True, "seed": inv.seed},
            "expected": {k: sum(r.expected == k for r in reqs) for k in ("feasible", "infeasible")},
            "systems": systems, **({"llm_partial": partial} if partial else {}), "surely_by_tier": surely_by_tier, "claim": claim,
            "per_request": rows}
    write_reports(REPORT_DIR, data)
    print("\n" + claim + f"\nreports written to {REPORT_DIR}")


if __name__ == "__main__":
    main()
