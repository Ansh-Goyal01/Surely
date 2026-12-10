"""Fixed repair workload for profiling: booked trips that the impact-sim disruption (Paris closed 15-17 Jun 2027)
touches. Built once (planning the book is not timed) and saved, so every profiling run repairs exactly the same
bookings. SIMULATED: synthetic trips on synthetic inventory.

  uv run --package surely-eval python -m perf.cases          # writes eval/perf/repair_cases.json
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from surely_inventory.tools import load_default
from surely_models import Itinerary, TripSpec
from surely_solver.engine import Engine

from impact_sim.run import SCENARIO_DISRUPTION, _book, _init_worker
from impact_sim.trips import generate_trips

CASES_PATH = Path(__file__).with_name("repair_cases.json")
N_CASES = 24
CLOSED_FROM, CLOSED_TO = date(2027, 6, 15), date(2027, 6, 17)


def _could_be_hit(spec: TripSpec) -> bool:
    """Cheap pre-filter before planning: the trip visits Paris and its window overlaps the closure."""
    return (any(c.code == SCENARIO_DISRUPTION.city for c in spec.cities)
            and spec.depart_earliest <= CLOSED_TO and spec.return_latest >= CLOSED_FROM)


def build_cases(n: int = N_CASES, procs: int = 2, batch: int = 8) -> list[dict]:
    """Plan candidates in small batches, in trip order, and stop once `n` affected bookings are found."""
    trips = [t for t in generate_trips(499) if _could_be_hit(t.spec)]
    print(f"{len(trips)} candidate trips visit Paris around the closure", flush=True)
    engine = Engine(load_default())
    cases: list[dict] = []
    with ProcessPoolExecutor(max_workers=procs, initializer=_init_worker) as pool:
        for i in range(0, len(trips), batch):
            jobs = [(t.trip_id, t.spec.model_dump_json()) for t in trips[i:i + batch]]
            for b in pool.map(_book, jobs):
                if b is None or len(cases) == n:
                    continue
                trip_id, spec_json, itn_json = b
                if engine.guard(Itinerary.model_validate_json(itn_json), SCENARIO_DISRUPTION) is not None:
                    cases.append({"trip_id": trip_id, "spec": json.loads(spec_json), "itinerary": json.loads(itn_json)})
            print(f"planned {min(i + batch, len(trips))}, affected so far {len(cases)}", flush=True)
            if len(cases) == n:
                break
    return cases


def load_cases() -> list[tuple[str, TripSpec, Itinerary]]:
    raw = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return [(c["trip_id"], TripSpec.model_validate(c["spec"]), Itinerary.model_validate(c["itinerary"])) for c in raw]


if __name__ == "__main__":
    built = build_cases()
    CASES_PATH.write_text(json.dumps(built, indent=1), encoding="utf-8")
    print(f"wrote {len(built)} affected bookings to {CASES_PATH}")
