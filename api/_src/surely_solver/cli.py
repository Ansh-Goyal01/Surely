"""`surely plan request.json` : plan a trip from the command line (synthetic inventory)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from surely_inventory.tools import load, load_default
from surely_models import TripSpec

from surely_solver.engine import Engine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="surely")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="plan a trip from a TripSpec JSON file")
    p.add_argument("request", type=Path)
    p.add_argument("--fixture", type=Path, help="inventory JSON (default: the synthetic fixture)")
    p.add_argument("--time-limit", type=float, default=0.6, help="seconds per solver run")
    p.add_argument("--json", action="store_true", help="print the full PlanResponse as JSON")
    args = parser.parse_args(argv)

    raw = json.loads(args.request.read_text(encoding="utf-8"))
    spec = TripSpec.model_validate(raw.get("spec", raw))
    engine = Engine(load(args.fixture) if args.fixture else load_default())
    resp = engine.plan(spec, time_limit=args.time_limit)

    if args.json:
        print(resp.model_dump_json(indent=2))
        return 0 if resp.status == "ok" else 1
    print(f"Surely plan [synthetic inventory]  status={resp.status}  time={resp.timings.total_s}s  "
          f"solves={resp.timings.solve_s}")
    for itn in resp.itineraries:
        checks = itn.proof.checks if itn.proof else []
        passed = sum(c.passed for c in checks)
        route = " > ".join([itn.flights[0].origin, *(leg.dest for leg in itn.flights)])
        print(f"  {itn.label:<16} INR {itn.total_cost:>9,}  utility {itn.utility:>3}  "
              f"free-cancel {itn.free_cancellation_items}  checks {passed}/{len(checks)}  {route}")
    for r in resp.relaxations:
        tag = f"INR {r.min_cost:,}" if r.feasible and r.min_cost is not None else "still infeasible"
        print(f"  relaxation: {r.label:<34} {tag}")
    if resp.status != "ok":
        print(f"  {resp.note}")
    return 0 if resp.status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
