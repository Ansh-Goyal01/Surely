"""Engine: planner + independent checker + relaxation probing behind one object.

The planner never imports the checker; this layer is where proof cards get attached, and any
itinerary the checker rejects is dropped and counted in `invalid` (it must stay 0).
"""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel
from surely_checker import Checker
from surely_models import Inventory, Itinerary, RepairProposal, Relaxation, TripSpec

from surely_solver.catalog import Catalog
from surely_solver.disruption import Disruption
from surely_solver.guard import Alert
from surely_solver.guard import guard as guard_trip
from surely_solver.planner import Outcome, plan_options
from surely_solver.profiling import recording, stage
from surely_solver.relax import probe
from surely_solver.repair import PolicyOutcome, propose_repair
from surely_solver.utility import Weights


RETRY_FACTOR = 3  # repair: time-limit multiplier for the one retry after an UNKNOWN solve
ESCALATION_LIMIT_S = 6.0  # plan: per-phase limit of the full-presolve escalation after an UNKNOWN fast solve
PRUNED_ESCALATION_LIMIT_S = 2.0  # plan: the pruned model with presolve, tried before the full escalation


class PlanTimings(BaseModel):
    total_s: float
    solve_s: list[float]
    stages: dict[str, float] = {}  # wall-clock seconds per stage (surely_solver.profiling)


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
    stages: dict[str, float] = {}  # wall-clock seconds per stage (surely_solver.profiling)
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
        with recording() as stages:
            return self._plan(spec, time_limit, workers, relax, stages)

    def _plan(self, spec: TripSpec, time_limit: float, workers: int, relax: bool,
              stages: dict[str, float]) -> PlanResponse:
        started = time.perf_counter()
        got, raw, escalated, proven_infeasible = self._plan_cascade(spec, time_limit)
        with stage("checker"):
            proved = [self.prove(o.itinerary, spec) for o in got if o.itinerary]
        valid = [p for p in proved if p.proof and p.proof.passed]
        solve_s = [round(o.seconds, 3) for o in raw]
        if valid:
            return PlanResponse(
                status="ok", itineraries=valid, invalid=len(proved) - len(valid), escalated=escalated,
                timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s,
                                    stages=dict(stages)),
                note="synthetic inventory" if self.inv.synthetic else "")
        status: Literal["infeasible", "unknown"] = "infeasible" if proven_infeasible else "unknown"
        with stage("probe"):
            relaxations = probe(spec, self.cat, workers=workers) if relax else []
        return PlanResponse(
            status=status, itineraries=[], relaxations=relaxations, invalid=len(proved) - len(valid), escalated=escalated,
            timings=PlanTimings(total_s=round(time.perf_counter() - started, 3), solve_s=solve_s,
                                stages=dict(stages)),
            note="no valid trip satisfies every hard constraint" if status == "infeasible"
            else "no solution found within the time limit")

    def _plan_cascade(self, spec: TripSpec, time_limit: float) -> tuple[list[Outcome], list[Outcome], bool, bool]:
        """Cheapest attempts first, stopping at the first that finds a plan:
        1. pruned candidates (top-K per city), fast;  2. pruned, with presolve (only if 1 ran out of time);
        3. every candidate, fast;  4. every candidate, with presolve and a longer limit (only if 3 ran out of time).
        A pruned model is a subset of the full one: its plans are real plans, but its INFEASIBLE proves nothing,
        so "no valid trip" is only concluded from an INFEASIBLE on the full candidate set.
        Returns (outcomes with an itinerary, every raw outcome, escalated, proven infeasible)."""
        raw: list[Outcome] = []

        def attempt(name: str, *, prune: bool, fast: bool, limit: float) -> tuple[list[Outcome], str]:
            with recording(name):
                got, outs = plan_options(spec, self.cat, time_limit=limit, weights=self.weights, fast=fast, prune=prune)
            raw.extend(outs)
            return got, outs[0].status  # outs[0] is the anchor (cheapest) solve

        got, status = attempt("pruned", prune=True, fast=True, limit=time_limit)
        escalated = False
        if not got and status == "UNKNOWN":
            escalated = True
            got, status = attempt("pruned_presolve", prune=True, fast=False, limit=PRUNED_ESCALATION_LIMIT_S)
        if got:
            return got, raw, escalated, False
        got, status = attempt("full", prune=False, fast=True, limit=time_limit)
        if not got and status == "UNKNOWN":
            # No incumbent in fast mode is not infeasibility: a full-presolve solve with a much longer limit
            # (hard cases: tight budgets over 5-6 cities). Costs latency, not validity.
            escalated = True
            got, status = attempt("escalation", prune=False, fast=False, limit=ESCALATION_LIMIT_S)
        return got, raw, escalated, not got and status == "INFEASIBLE"

    def guard(self, itn: Itinerary, d: Disruption) -> Alert | None:
        return guard_trip(itn, d, self.cat)

    def repair(self, spec: TripSpec, itn: Itinerary, d: Disruption, *, keep: frozenset[str] = frozenset(),
               time_limit: float = 1.0) -> RepairResponse:
        """Guard, then penalty-aware repair; the proposal is only returned if the checker accepts it."""
        with recording() as stages:
            started = time.perf_counter()
            with stage("guard"):
                alert = self.guard(itn, d)
            if alert is None:
                return RepairResponse(status="unaffected", note="the disruption does not touch this booking")
            out = propose_repair(spec, itn, d, self.cat, keep=keep, time_limit=time_limit)
            if out.status == "unknown":  # no incumbent yet is not infeasibility: one longer retry
                with recording("retry"):
                    out = propose_repair(spec, itn, d, self.cat, keep=keep, time_limit=time_limit * RETRY_FACTOR)
            elapsed = round(time.perf_counter() - started, 3)
            if out.proposal is None:
                note = ("no valid trip survives this disruption without breaking a locked item"
                        if out.status == "infeasible" else "no repair found within the time limit")
                return RepairResponse(status=out.status, alert=alert, seconds=elapsed, note=note,  # type: ignore[arg-type]
                                      stages=dict(stages))
            with stage("checker"):
                proved = self.prove(out.proposal.itinerary, out.spec)
            if proved.proof is None or not proved.proof.passed:
                return RepairResponse(status="unknown", alert=alert, seconds=elapsed, stages=dict(stages),
                                      note="the repaired plan failed the independent checker and was withheld")
            proposal = out.proposal.model_copy(update={"itinerary": proved, "proof": proved.proof})
            return RepairResponse(status="ok", alert=alert, proposal=proposal, comparison=out.policies, seconds=elapsed,
                                  proposal_seconds=round(out.seconds, 3), stages=dict(stages))
