"""Run the impact simulation: a book of synthetic trips, one disruption, three recovery policies.

  uv run --package surely-eval python -m impact_sim.run              # 500 trips, writes eval/reports/impact_sim.*
  uv run --package surely-eval python -m impact_sim.run --trips 40   # quick check

Everything is SIMULATED (synthetic inventory, synthetic trips). Planning the book runs in parallel and is not
timed. Repairs run one at a time so the reported latencies are not inflated by CPU contention.
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from surely_inventory.tools import load_default
from surely_models import Itinerary, TripSpec
from surely_solver.disruption import Disruption
from surely_solver.engine import Engine
from surely_solver.planner import plan
from surely_solver.policies import item_policies

from impact_sim.summary import aggregate, write_reports
from impact_sim.trips import SEED, TripRequest, booked_budget, generate_trips

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "eval" / "reports"
PLAN_LIMIT_S = 10.0
MANUAL_MINUTES = 45  # assumption A-IMP-2: an advisor needs about 45 minutes to re-plan one trip by hand
SCENARIO_DISRUPTION = Disruption(kind="city_closed", city="PAR", start=date(2027, 6, 15), end=date(2027, 6, 17),
                                 at=date(2027, 6, 10), note="Paris closed 15-17 Jun")
POLICY_OF = {"cancel_refund": "cancel_refund", "naive_replan": "manual_rebook", "surely_repair": "surely_repair"}

_engine: Engine | None = None


def _init_worker() -> None:
    global _engine
    _engine = Engine(load_default())


def _book(args: tuple[str, str]) -> tuple[str, str, str] | None:
    """Plan the cheapest itinerary for one trip and book it at a realistic budget. None if unplannable."""
    trip_id, spec_json = args
    assert _engine is not None
    spec = TripSpec.model_validate_json(spec_json)
    out = plan(spec, _engine.cat, "cheapest", time_limit=PLAN_LIMIT_S, workers=2)
    if out.itinerary is None:
        return None
    booked = spec.model_copy(update={"budget": booked_budget(out.itinerary.total_cost)})
    proved = _engine.prove(out.itinerary, booked)
    if proved.proof is None or not proved.proof.passed:
        return None
    return trip_id, booked.model_dump_json(), proved.model_dump_json()


def _cell(retained: bool, gtv: int, penalties: int, extra: int, changed: int, cap: int) -> dict:
    """Value retained is capped at the trip's original booked value (A-IMP-3): a repaired trip that costs more
    than the original does not count as more than 100% retained."""
    return {"retained": int(retained), "gtv_retained": min(gtv, cap), "penalties": penalties, "extra_cost": extra,
            "changed": changed}


def _row(engine: Engine, trip_id: str, spec: TripSpec, itn: Itinerary) -> dict | None:
    """Repair one booked trip. None when the disruption does not touch it."""
    resp = engine.repair(spec, itn, SCENARIO_DISRUPTION)
    if resp.status == "unaffected":
        return None
    cancel_pen = sum(p.penalty_now for p in item_policies(itn, engine.cat, SCENARIO_DISRUPTION.at))
    items = len(itn.flights) + len(itn.stays) + len(itn.activities)
    fallback = _cell(False, 0, cancel_pen, cancel_pen, items, itn.total_cost)  # no repair: cancelled and refunded
    cells = {"cancel_refund": fallback, "manual_rebook": fallback, "surely_repair": fallback}
    if resp.status == "ok":
        for outcome in resp.comparison:
            cells[POLICY_OF[outcome.name]] = _cell(outcome.trip_retained, outcome.gtv_retained, outcome.penalties,
                                                   outcome.extra_cost, outcome.changed_items, itn.total_cost)
    return {"trip_id": trip_id, "original_cost": itn.total_cost, "cancel_penalty": cancel_pen, "status": resp.status,
            "seconds": resp.seconds, "proposal_seconds": resp.proposal_seconds, "policies": cells}


def _claim(data: dict) -> str:
    p = data["policies"]
    s, m, c = p["surely_repair"], p["manual_rebook"], p["cancel_refund"]
    return (f"In a SIMULATED disruption (Paris closed 15-17 Jun 2027) over {data['trips_total']} synthetic trips, "
            f"{data['trips_affected']} were affected. Surely repair kept {s['pct_trips_retained']}% of them and "
            f"{s['pct_gtv_retained']}% of their booked value, versus {m['pct_trips_retained']}% / {m['pct_gtv_retained']}% for a "
            f"manual re-plan (assumed model) and {c['pct_trips_retained']}% / {c['pct_gtv_retained']}% for cancel-and-refund. "
            f"Penalties paid: {s['penalties_paid']:,} INR (Surely) vs {c['penalties_paid']:,} INR (cancel and refund).")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trips", type=int, default=500)
    parser.add_argument("--procs", type=int, default=4, help="processes used to plan the book (not timed)")
    parser.add_argument("--out", type=Path, default=REPORT_DIR)
    args = parser.parse_args()

    trips: list[TripRequest] = generate_trips(args.trips)
    started = time.perf_counter()
    jobs = [(t.trip_id, t.spec.model_dump_json()) for t in trips]
    with ProcessPoolExecutor(max_workers=args.procs, initializer=_init_worker) as pool:
        booked = [b for b in pool.map(_book, jobs, chunksize=4) if b is not None]
    print(f"booked {len(booked)} of {len(trips)} trips in {time.perf_counter() - started:.0f}s")

    engine = Engine(load_default())
    rows, unaffected = [], 0
    for i, (trip_id, spec_json, itn_json) in enumerate(booked, 1):
        row = _row(engine, trip_id, TripSpec.model_validate_json(spec_json), Itinerary.model_validate_json(itn_json))
        if row is None:
            unaffected += 1
        else:
            rows.append(row)
            print(f"{trip_id} {row['status']:<10} {row['proposal_seconds']:.2f}s  ({i}/{len(booked)})")
    scenario = {"description": "Paris closed 15-17 Jun 2027", "detected_on": SCENARIO_DISRUPTION.at.isoformat(), "seed": SEED,
                "inventory_seed": engine.inv.seed, "synthetic": True}
    data = aggregate(rows, trips_total=len(booked), unaffected=unaffected, manual_minutes=MANUAL_MINUTES, scenario=scenario)
    data["claim"] = _claim(data)
    data["per_trip"] = rows
    write_reports(args.out, data)
    print("\n" + data["claim"] + f"\nreports written to {args.out}")


if __name__ == "__main__":
    main()
