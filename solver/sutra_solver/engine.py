"""Engine: planner + independent checker + relaxation probing behind one object.

The planner never imports the checker; this layer is where proof cards get attached, and any
itinerary the checker rejects is dropped and counted in `invalid` (it must stay 0).
"""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel
from sutra_checker import Checker
from sutra_models import Inventory, Itinerary, RepairProposal, Relaxation, TripSpec

from sutra_solver.catalog import Catalog
from sutra_solver.disruption import Disruption
from sutra_solver.guard import Alert
from sutra_solver.guard import guard as guard_trip
from sutra_solver.planner import plan_options
from sutra_solver.relax import probe
from sutra_solver.repair import PolicyOutcome, propose_repair
from sutra_solver.utility import Weights


RETRY_FACTOR = 3  # repair: time-limit multiplier for the one retry after an UNKNOWN solve
ESCALATION_LIMIT_S = 6.0  # plan: per-phase limit of the full-presolve escalation after an UNKNOWN fast solve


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
    escalated: bool = False  # fast mode found nothing; the answer came from the slower full solve
    note: str = ""


class RepairResponse(BaseModel):
    status: Literal["ok", "infeasible", "unknown", "unaffected"]
    alert: Alert | None = None
    proposal: RepairProposal | None = None
    comparison: list[PolicyOutcome] = []
    seconds: float = 0.0  # total, including the checker and the comparison
    proposal_seconds: float = 0.0  # time until the repair itself was solved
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
        escalated = False
        if not got and any(o.status == "UNKNOWN" for o in raw):
            # No incumbent in fast mode is not infeasibility: escalate to a full-presolve solve with
            # a much longer limit (hard cases: tight budgets over 5-6 cities). Costs latency, not validity.
            escalated = True
            got, again = plan_options(spec, self.cat, time_limit=ESCALATION_LIMIT_S, weights=self.weights,
                                      workers=8, fast=False)
            raw = [*raw, *again]
        proved = [self.prove(o.itinerary, spec) for o in got if o.itinerary]
        valid = [p for p in proved if p.proof and p.proof.passed]
        solve_s = [round(o.seconds, 3) for o in raw]
        if valid:
            return PlanResponse(
                status="ok", itineraries=valid, invalid=len(proved) - len(valid), escalated=escalated,
                timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s),
                note="synthetic inventory" if self.inv.synthetic else "")
        statuses = {o.status for o in raw}
        status: Literal["infeasible", "unknown"] = "infeasible" if "INFEASIBLE" in statuses else "unknown"
        relaxations = probe(spec, self.cat, workers=workers) if relax else []
        return PlanResponse(
            status=status, itineraries=[], relaxations=relaxations, invalid=len(proved) - len(valid), escalated=escalated,
            timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s),
            note="no valid trip satisfies every hard constraint" if status == "infeasible"
            else "no solution found within the time limit")

    def guard(self, itn: Itinerary, d: Disruption) -> Alert | None:
        return guard_trip(itn, d, self.cat)

    def repair(self, spec: TripSpec, itn: Itinerary, d: Disruption, *, keep: frozenset[str] = frozenset(),
               time_limit: float = 1.0) -> RepairResponse:
        """Guard, then penalty-aware repair; the proposal is only returned if the checker accepts it."""
        started = time.perf_counter()
        alert = self.guard(itn, d)
        if alert is None:
            return RepairResponse(status="unaffected", note="the disruption does not touch this booking")
        out = propose_repair(spec, itn, d, self.cat, keep=keep, time_limit=time_limit)
        if out.status == "unknown":  # no incumbent yet is not infeasibility: one longer retry
            out = propose_repair(spec, itn, d, self.cat, keep=keep, time_limit=time_limit * RETRY_FACTOR)
        elapsed = round(time.perf_counter() - started, 3)
        if out.proposal is None:
            note = ("no valid trip survives this disruption without breaking a locked item"
                    if out.status == "infeasible" else "no repair found within the time limit")
            return RepairResponse(status=out.status, alert=alert, seconds=elapsed, note=note)  # type: ignore[arg-type]
        proved = self.prove(out.proposal.itinerary, out.spec)
        if proved.proof is None or not proved.proof.passed:
            return RepairResponse(status="unknown", alert=alert, seconds=elapsed,
                                  note="the repaired plan failed the independent checker and was withheld")
        proposal = out.proposal.model_copy(update={"itinerary": proved, "proof": proved.proof})
        return RepairResponse(status="ok", alert=alert, proposal=proposal, comparison=out.policies, seconds=elapsed,
                              proposal_seconds=round(out.seconds, 3))
