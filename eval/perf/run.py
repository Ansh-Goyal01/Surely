"""Profile plan and repair end to end; save the numbers for a before/after comparison.

  uv run --package surely-eval python -m perf.run --label before            # eval/reports/perf_before.json
  uv run --package surely-eval python -m perf.run --label after --llm gemini-flash-latest
  uv run --package surely-eval python -m perf.compare before after         # eval/reports/perf.md

Stages:
- cold start: a fresh solver service (uvicorn) from process start to its first and second /plan answers;
- LLM intake: POST /api/intake on a fresh gateway, mock LLM (and optionally a real model over its API);
- inventory fetch: loading the fixture and building the index (once per process; zero per request when warm);
- plan: the 50 breaking-test requests, in process, one at a time, with stage timings from the engine;
- repair: the fixed bookings in eval/perf/repair_cases.json under the impact-sim disruption.
Everything runs one request at a time so no timing is inflated by another request. SIMULATED inventory.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx
from surely_inventory.tools import load_default
from surely_solver.catalog import Catalog
from surely_solver.engine import Engine

from breaking_test.requests import apply_injections, load_requests
from breaking_test.run import load_dotenv
from impact_sim.run import SCENARIO_DISRUPTION
from perf.cases import load_cases

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "eval" / "reports"
GATEWAY_EXE = ROOT / "gateway" / "bin" / "gateway.exe"
SOLVER_PORT, GATEWAY_PORT = 8011, 8091  # spare ports: never the dev stack's 8001/8080


def summary(xs: list[float]) -> dict[str, float]:
    if not xs:
        return {"n": 0}
    s = sorted(xs)
    return {"n": len(s), "median": round(statistics.median(s), 3), "mean": round(statistics.fmean(s), 3),
            "p95": round(s[min(len(s) - 1, int(0.95 * (len(s) - 1) + 0.5))], 3), "max": round(s[-1], 3)}


def stage_summary(rows: list[dict]) -> dict[str, dict[str, float]]:
    names = sorted({k for r in rows for k in r["stages"]})
    return {n: summary([r["stages"].get(n, 0.0) for r in rows]) for n in names}


def _wait_port(port: int, timeout: float = 60.0) -> float:
    started = time.perf_counter()
    while time.perf_counter() - started < timeout:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return time.perf_counter() - started
        time.sleep(0.05)
    raise TimeoutError(f"port {port} did not open")


def _spawn_solver(warm: bool = True) -> subprocess.Popen:
    env = {**os.environ, "SOLVER_WARMUP": "1" if warm else "0"}
    return subprocess.Popen([sys.executable, "-m", "uvicorn", "surely_solver.app:app", "--host", "127.0.0.1",
                             "--port", str(SOLVER_PORT), "--log-level", "warning"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# One kept-alive client for every timed call. A fresh httpx client per call costs ~0.8 s on Windows (it loads the
# TLS certificate bundle) and would be counted as Surely's time; the Go gateway reuses its connections the same way.
HTTP = httpx.Client(timeout=300)


def _one_cold_start(spec_json: dict, warm: bool) -> dict:
    proc = _spawn_solver(warm)
    try:
        ready = _wait_port(SOLVER_PORT, timeout=120)
        out = {"port_open_s": ready}
        for name in ("first_plan_s", "second_plan_s", "third_plan_s"):
            t = time.perf_counter()
            HTTP.post(f"http://127.0.0.1:{SOLVER_PORT}/plan", json={"spec": spec_json}).raise_for_status()
            out[name] = time.perf_counter() - t
        out["start_to_first_answer_s"] = ready + out["first_plan_s"]
        return out
    finally:
        proc.terminate()
        proc.wait(timeout=30)


def cold_start(spec_json: dict, warm: bool, runs: int = 3) -> dict:
    """Process start -> port open -> first, second and third /plan on a fresh solver service; median of `runs`
    fresh starts (a single start is dominated by disk-cache noise)."""
    starts = [_one_cold_start(spec_json, warm) for _ in range(runs)]
    out: dict = {"warmup_at_startup": warm, "runs": runs}
    for key in starts[0]:
        out[key] = round(statistics.median(s[key] for s in starts), 3)
    return out


def intake(texts: list[str], provider: str, model: str, repeats: int, spec_json: dict | None = None) -> dict:
    """POST /api/intake on a fresh gateway (backed by a fresh solver). With the mock LLM the time is the
    gateway's own work plus its solver calls; a real model adds its API round trips on top."""
    if not GATEWAY_EXE.exists():
        return {"skipped": f"{GATEWAY_EXE} not built"}
    env = {**os.environ, "GATEWAY_PORT": str(GATEWAY_PORT), "SOLVER_URL": f"http://127.0.0.1:{SOLVER_PORT}",
           "LLM_PROVIDER": provider, "LLM_MODEL": model, "APPROVAL_SECRET": "perf-only"}
    solver = _spawn_solver()
    gateway = None
    try:
        _wait_port(SOLVER_PORT, timeout=120)
        HTTP.get(f"http://127.0.0.1:{SOLVER_PORT}/health")  # warm the solver: intake is timed alone
        gateway = subprocess.Popen([str(GATEWAY_EXE)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        _wait_port(GATEWAY_PORT)
        latencies, failures, errors = [], 0, []
        for _ in range(repeats):
            for text in texts:
                t = time.perf_counter()
                r = HTTP.post(f"http://127.0.0.1:{GATEWAY_PORT}/api/intake", json={"text": text})
                body = r.json() if r.status_code == 200 else {}
                if r.status_code == 200 and not body.get("errors"):
                    latencies.append(time.perf_counter() - t)
                else:  # an intake that answers "could not read that" is a failure, not a fast success
                    failures += 1
                    errors += [e[:120] for e in body.get("errors") or [f"HTTP {r.status_code}"]]
        solver_calls = {}
        if spec_json is not None:  # attribute the gateway's time: the solver calls intake makes, timed directly
            for path, body in (("/spec/validate", spec_json), ("/recommend", {"interests": ["museums"], "nights": 4})):
                ts = []
                for _ in range(5):
                    t = time.perf_counter()
                    HTTP.post(f"http://127.0.0.1:{SOLVER_PORT}{path}", json=body).raise_for_status()
                    ts.append(time.perf_counter() - t)
                solver_calls[path] = summary(ts)
        return {"provider": provider, "model": model or "mock", "latency_s": summary(latencies), "failures": failures,
                "errors": sorted(set(errors)), "solver_calls_s": solver_calls}
    finally:
        for p in (gateway, solver):
            if p is not None:
                p.terminate()
                p.wait(timeout=30)


def inventory_fetch() -> dict:
    t = time.perf_counter()
    inv = load_default()
    t_load = time.perf_counter() - t
    t = time.perf_counter()
    Catalog(inv)
    return {"load_fixture_s": round(t_load, 3), "build_index_s": round(time.perf_counter() - t, 3),
            "flights": len(inv.flights), "hotels": len(inv.hotels), "activities": len(inv.activities),
            "per_request_when_warm_s": 0.0}


def plans() -> dict:
    reqs = load_requests()
    base = load_default()
    cache: dict[str, Engine] = {}
    rows = []
    for req in reqs:
        key = repr(req.injections)
        if key not in cache:
            cache.clear()  # one engine at a time keeps memory low; building it is not part of the request
            cache[key] = Engine(apply_injections(base, req.injections))
        engine = cache[key]
        t = time.perf_counter()
        resp = engine.plan(req.spec)
        wall = time.perf_counter() - t
        if resp.status == "ok":
            outcome = "valid" if req.expected == "feasible" else "invalid_feasible_claim"
        elif resp.status == "infeasible":
            outcome = "correct_infeasible" if req.expected == "infeasible" else "wrong_infeasible"
        else:
            outcome = "no_answer"
        rows.append({"id": req.id, "tier": req.tier, "expected": req.expected, "status": resp.status,
                     "outcome": outcome, "options": len(resp.itineraries), "invalid": resp.invalid,
                     "escalated": resp.escalated, "wall_s": round(wall, 3), "total_s": resp.timings.total_s,
                     "stages": resp.timings.stages,
                     "cheapest_cost": min((i.total_cost for i in resp.itineraries), default=None)})
        print(f"plan {req.id} {req.tier} {resp.status:<10} {wall:6.2f}s escalated={resp.escalated}", flush=True)
    outcomes = {o: sum(r["outcome"] == o for r in rows) for o in
                ("valid", "correct_infeasible", "wrong_infeasible", "invalid_feasible_claim", "no_answer")}
    return {"requests": len(rows), "outcomes": outcomes, "invalid_itineraries": sum(r["invalid"] for r in rows),
            "escalated": sum(r["escalated"] for r in rows), "wall_s": summary([r["wall_s"] for r in rows]),
            "stages": stage_summary(rows), "rows": rows}


def repairs() -> dict:
    engine = Engine(load_default())
    rows = []
    for trip_id, spec, itn in load_cases():
        t = time.perf_counter()
        resp = engine.repair(spec, itn, SCENARIO_DISRUPTION)
        wall = time.perf_counter() - t
        p = resp.proposal
        rows.append({"trip_id": trip_id, "status": resp.status, "wall_s": round(wall, 3),
                     "proposal_s": resp.proposal_seconds, "stages": resp.stages,
                     "penalties_paid": p.penalties_paid if p else None, "changes": p.change_count if p else None,
                     "price_delta": p.price_delta if p else None})
        print(f"repair {trip_id} {resp.status:<10} {wall:6.2f}s", flush=True)
    ok = [r for r in rows if r["status"] == "ok"]
    return {"cases": len(rows), "statuses": {s: sum(r["status"] == s for r in rows) for s in {r["status"] for r in rows}},
            "wall_s": summary([r["wall_s"] for r in rows]), "proposal_s": summary([r["proposal_s"] for r in ok]),
            "stages": stage_summary(rows),
            "quality": {"penalties_paid_total": sum(r["penalties_paid"] for r in ok),
                        "changes_total": sum(r["changes"] for r in ok),
                        "price_delta_total": sum(r["price_delta"] for r in ok)},
            "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--llm", default="", help="also time intake with this model over the LLM_* API in .env")
    parser.add_argument("--skip", nargs="*", default=[], choices=["cold", "intake", "plan", "repair"])
    parser.add_argument("--cold-unwarmed", action="store_true",
                        help="start the solver with SOLVER_WARMUP=0 (how the service started before the warm-up)")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    reqs = load_requests()
    out = REPORT_DIR / f"perf_{args.label}.json"
    # A partial run (--skip) updates only the sections it measures and keeps the rest of an existing report.
    data: dict = json.loads(out.read_text(encoding="utf-8")) if args.skip and out.exists() else {}
    data.update({"label": args.label, "synthetic": True, "machine": {
        "os": platform.platform(), "cpus": os.cpu_count(), "python": platform.python_version()},
        "inventory_fetch": inventory_fetch()})
    if "cold" not in args.skip:
        data["cold_start"] = cold_start(reqs[0].spec.model_dump(mode="json"), warm=not args.cold_unwarmed)
        print("cold start", data["cold_start"], flush=True)
    if "intake" not in args.skip:
        texts = [r.text for r in reqs[:5]]
        data["intake"] = {"mock": intake(texts, "mock", "", repeats=2, spec_json=reqs[0].spec.model_dump(mode="json"))}
        if args.llm:
            data["intake"]["llm"] = intake(texts[:3], "openai", args.llm, repeats=1)
        print("intake", {k: v.get("latency_s") for k, v in data["intake"].items()}, flush=True)
    if "plan" not in args.skip:
        data["plan"] = plans()
    if "repair" not in args.skip:
        data["repair"] = repairs()
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
