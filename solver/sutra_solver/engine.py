"""Engine: planner + independent checker + relaxation probing behind one object.

The planner never imports the checker; this layer is where proof cards get attached, and any
itinerary the checker rejects is dropped and counted in `invalid` (it must stay 0).
"""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel
from sutra_checker import Checker
from sutra_models import Inventory, Itinerary, Relaxation, TripSpec

from sutra_solver.catalog import Catalog
from sutra_solver.planner import plan_options
from sutra_solver.relax import probe
from sutra_solver.utility import Weights


RETRY_FACTOR = 3  # time-limit multiplier for the one retry after an UNKNOWN (no incumbent) solve


class PlanTimings(BaseModel):
    total_s: float
    solve_s: list[float]


class PlanResponse(BaseModel):
    status: Literal["ok", "infeasible", "unknown"]
    itineraries: list[Itinerary]
    relaxations: list[Relaxation] = []
    invalid: int = 0  # itineraries rejected by the checker; must be 0
    timings: PlanTimings
    synthetic: bool = True
    note: str = ""


class Engine:
    def __init__(self, inv: Inventory, weights: Weights = Weights()) -> None:
        self.inv = inv
        self.cat = Catalog(inv)
        self.checker = Checker(inv)
        self.weights = weights

    def prove(self, itn: Itinerary, spec: TripSpec) -> Itinerary:
        return itn.model_copy(update={"proof": self.checker.check(itn, spec)})

    def plan(self, spec: TripSpec, *, time_limit: float = 0.7, workers: int = 4,
             relax: bool = True) -> PlanResponse:
        started = time.perf_counter()
        got, raw = plan_options(spec, self.cat, time_limit=time_limit, weights=self.weights, workers=workers)
        if not got and any(o.status == "UNKNOWN" for o in raw):
            # No incumbent yet (cold start / loaded machine) is not infeasibility: retry with more time.
            got, again = plan_options(spec, self.cat, time_limit=time_limit * RETRY_FACTOR,
                                      weights=self.weights, workers=workers)
            raw = [*raw, *again]
        proved = [self.prove(o.itinerary, spec) for o in got if o.itinerary]
        valid = [p for p in proved if p.proof and p.proof.passed]
        solve_s = [round(o.seconds, 3) for o in raw]
        if valid:
            return PlanResponse(
                status="ok", itineraries=valid, invalid=len(proved) - len(valid),
                timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s),
                note="synthetic inventory" if self.inv.synthetic else "")
        statuses = {o.status for o in raw}
        status: Literal["infeasible", "unknown"] = "infeasible" if "INFEASIBLE" in statuses else "unknown"
        relaxations = probe(spec, self.cat, workers=workers) if relax else []
        return PlanResponse(
            status=status, itineraries=[], relaxations=relaxations, invalid=len(proved) - len(valid),
            timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s),
            note="no valid trip satisfies every hard constraint" if status == "infeasible"
            else "no solution found within the time limit")
