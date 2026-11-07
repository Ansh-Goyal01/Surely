"""Ranked relaxations: "what would make this feasible / cheaper?" probed with the real solver."""

from __future__ import annotations

from datetime import timedelta

from sutra_models import Relaxation, TripSpec

from sutra_solver.catalog import Catalog
from sutra_solver.planner import plan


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


def probe(spec: TripSpec, cat: Catalog, *, time_limit: float = 0.5, workers: int = 8) -> list[Relaxation]:
    """Cheapest-plan cost under each relaxation, ranked feasible-first then by cost."""
    base = plan(spec, cat, "cheapest", time_limit=time_limit, workers=workers)
    base_cost = base.itinerary.total_cost if base.itinerary else None
    results: list[Relaxation] = []
    for label, variant in _variants(spec):
        out = plan(variant, cat, "cheapest", time_limit=time_limit, workers=workers)
        cost = out.itinerary.total_cost if out.itinerary else None
        saving = base_cost - cost if base_cost is not None and cost is not None else None
        results.append(Relaxation(label=label, feasible=cost is not None, min_cost=cost, saving=saving))
    results.sort(key=lambda r: (not r.feasible, r.min_cost if r.min_cost is not None else 10**12))
    return results
