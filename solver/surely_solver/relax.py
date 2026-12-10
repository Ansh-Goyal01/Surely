"""Ranked relaxations: "what would make this feasible / cheaper?" probed with the real solver."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from surely_models import Relaxation, TripSpec

from surely_solver.catalog import Catalog
from surely_solver.planner import plan


def _variants(spec: TripSpec) -> list[tuple[str, TripSpec]]:
    out: list[tuple[str, TripSpec]] = [
        ("flexible by 2 days", spec.model_copy(update={
            "depart_earliest": spec.depart_earliest - timedelta(days=2),
            "return_latest": spec.return_latest + timedelta(days=2)})),
        ("budget +10%", spec.model_copy(update={"budget": int(spec.budget * 1.10)})),
        ("budget +25%", spec.model_copy(update={"budget": int(spec.budget * 1.25)})),
        ("one more night allowed per city", spec.model_copy(update={
            "cities": [c.model_copy(update={"max_nights": c.max_nights + 1}) for c in spec.cities]})),
    ]
    if spec.min_stars > 0:
        out.append((f"accept {spec.min_stars - 1}-star hotels",
                    spec.model_copy(update={"min_stars": spec.min_stars - 1})))
    if len(spec.cities) > 1:
        for city in spec.cities:
            rest = [c for c in spec.cities if c.code != city.code]
            label = f"drop optional city {city.code}" if not city.must else f"skip {city.code}"
            out.append((label, spec.model_copy(update={"cities": rest})))
    return out


PROBE_THREADS = 4  # variants solved concurrently; each solve gets PROBE_WORKERS CP-SAT workers
PROBE_WORKERS = 2


def _solve(spec: TripSpec, cat: Catalog, time_limit: float):
    # Same settings as the planner's fast path: presolve alone can eat a short budget on multi-city trips.
    return plan(spec, cat, "cheapest", time_limit=time_limit, workers=PROBE_WORKERS, presolve=False)


def probe(spec: TripSpec, cat: Catalog, *, time_limit: float = 2.0, workers: int = 8) -> list[Relaxation]:
    """Cheapest-plan cost under each relaxation, ranked feasible-first then by cost.

    Only what the solver established is reported: a plan was found (feasible), or CP-SAT proved there is none
    (infeasible). A variant that is still undecided at the time limit is left out, never reported as infeasible.
    `workers` is kept for API compatibility; the variants share the machine instead (PROBE_THREADS x PROBE_WORKERS).
    """
    variants = _variants(spec)
    with ThreadPoolExecutor(max_workers=PROBE_THREADS) as pool:
        base_future = pool.submit(_solve, spec, cat, time_limit)
        outs = list(pool.map(lambda v: _solve(v[1], cat, time_limit), variants))
        base = base_future.result()
    base_cost = base.itinerary.total_cost if base.itinerary else None
    results: list[Relaxation] = []
    for (label, _variant), out in zip(variants, outs):
        cost = out.itinerary.total_cost if out.itinerary else None
        if cost is None and out.status != "INFEASIBLE":
            continue  # undecided: not evidence of anything
        saving = base_cost - cost if base_cost is not None and cost is not None else None
        results.append(Relaxation(label=label, feasible=cost is not None, min_cost=cost, saving=saving))
    results.sort(key=lambda r: (not r.feasible, r.min_cost if r.min_cost is not None else 10**12))
    return results
