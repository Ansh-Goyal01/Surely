"""The 50 hard requests, generated with a fixed seed.

Ground truth: a request is "feasible" only if the solver found a plan for it with a long time
limit; "infeasible" only if CP-SAT PROVED it infeasible (so every infeasible label is a proof,
not a guess). Candidates the solver cannot decide are discarded and redrawn. Limitation: the
feasible set is therefore "solvable by CP-SAT in 8 s"; see docs/ASSUMPTIONS.md.

Tiers: T1 3 cities | T2 4 cities, families, required activities | T3 5-6 cities, tight budgets |
T4 sold-out nights, forced hub connections, closed days | I deliberately impossible (8).
"""

from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from surely_inventory.tools import load_default, with_city_closed, with_sold_out
from surely_models import Inventory, TripSpec
from surely_solver.catalog import Catalog
from surely_solver.planner import plan
from surely_solver.samples import make_spec

SEED = 20261107
REQUESTS_PATH = Path(__file__).with_name("requests.json")
DECIDE_LIMIT_S = 8.0
LOOSE_BUDGET = 5_000_000
POOL = ["PAR", "ROM", "FLR", "BCN", "AMS", "PRG", "VIE", "IST"]
TIER_SIZES = {"T1": 12, "T2": 14, "T3": 10, "T4": 6, "I": 8}
INTERESTS = ["museums", "food", "history", "architecture", "nightlife"]


class Request(BaseModel):
    id: str
    tier: str
    text: str
    spec: TripSpec
    injections: list[dict] = []
    expected: Literal["feasible", "infeasible"]
    min_cost: int | None = None
    note: str = ""


def apply_injections(inv: Inventory, injections: list[dict]) -> Inventory:
    for inj in injections:
        dates = [date.fromisoformat(d) for d in inj["dates"]]
        inv = (with_sold_out if inj["type"] == "sold_out" else with_city_closed)(inv, inj["city"], dates)
    return inv


def decide(spec: TripSpec, inv: Inventory) -> tuple[str, int | None]:
    out = plan(spec, Catalog(inv), "cheapest", time_limit=DECIDE_LIMIT_S, workers=8)
    if out.itinerary:
        return "feasible", out.itinerary.total_cost
    return ("infeasible" if out.status == "INFEASIBLE" else "unknown"), None


def render_text(spec: TripSpec, names: dict[str, str], note: str = "") -> str:
    cities = [names[c.code] + ("" if c.must else " (if it fits)") for c in spec.cities]
    listed = ", ".join(cities[:-1]) + (" and " if len(cities) > 1 else "") + cities[-1]
    flex = (spec.return_latest - spec.depart_earliest).days - (spec.total_nights_min or 0)
    who = f"{spec.adults} adult{'s' if spec.adults > 1 else ''}" + (f" and {spec.children} children" if spec.children else "")
    parts = [f"We are {who} flying from {names[spec.origin]}. We want to visit {listed} for "
             f"{spec.total_nights_min} nights in total, leaving on or after {spec.depart_earliest:%d %B %Y} and "
             f"back home by {spec.return_latest:%d %B %Y} (the window allows {flex} days of flexibility). "
             f"Total budget {spec.budget:,} INR. Hotels of at least {spec.min_stars} stars. "
             f"Pace: {spec.pace}. We enjoy {', '.join(spec.interests) or 'a bit of everything'}."]
    if spec.required_activity_tags:
        parts.append(f"We must do a {' and a '.join(spec.required_activity_tags)} activity.")
    if spec.required_activity_ids:
        parts.append(f"We must include activity {', '.join(spec.required_activity_ids)}.")
    if note:
        parts.append(note)
    return " ".join(parts)


def _ceil_k(x: float) -> int:
    return int(math.ceil(x / 1000.0) * 1000)


def _draw(rng: random.Random, tier: str, inv: Inventory, k: int) -> dict:
    """One candidate: {spec, injections, expected, factor, note}."""
    depart = date(2027, 6, rng.randint(4, 12))
    common = dict(depart=depart, interests=rng.sample(INTERESTS, 2), min_stars=rng.choice([0, 3, 3]),
                  pace=rng.choice(["relaxed", "moderate", "packed"]), flex=rng.choice([0, 1, 2]))
    if tier == "T1":
        cities = rng.sample(POOL, 3)
        return dict(spec=make_spec(cities, nights=rng.randint(6, 9), adults=rng.choice([1, 2]),
                                   budget=LOOSE_BUDGET, **common), injections=[], expected="feasible",
                    factor=rng.uniform(1.5, 2.2), note="")
    if tier == "T2":
        cities = rng.sample(POOL, 4)
        tags = sorted(set.intersection(*[{t for t in c.tags} for c in inv.cities if c.code in cities[:2]]) or {"food"})
        extra = {"required_activity_tags": [rng.choice(tags)]} if rng.random() < 0.5 else {}
        return dict(spec=make_spec(cities, nights=rng.randint(8, 11), adults=rng.randint(2, 4),
                                   children=rng.randint(0, 2), budget=LOOSE_BUDGET, **common, **extra),
                    injections=[], expected="feasible", factor=rng.uniform(1.25, 1.6), note="")
    if tier == "T3":
        n = rng.choice([5, 6])
        nights = rng.randint(9, 11) if n == 5 else rng.randint(11, 14)
        return dict(spec=make_spec(rng.sample(POOL, n), nights=nights, adults=rng.randint(2, 5), max_city_nights=4,
                                   budget=LOOSE_BUDGET, **common), injections=[], expected="feasible",
                    factor=rng.uniform(1.05, 1.12), note="")
    if tier == "T4":
        kind = k % 3
        if kind == 0:  # a must-visit city is sold out for three nights in the middle of the window
            cities = rng.sample(POOL, 3)
            spec = make_spec(cities, nights=8, adults=2, budget=LOOSE_BUDGET, **common)
            start = spec.depart_earliest + timedelta(days=rng.randint(2, 4))
            dates = [(start + timedelta(i)).isoformat() for i in range(3)]
            return dict(spec=spec, injections=[{"type": "sold_out", "city": cities[0], "dates": dates}],
                        expected="feasible", factor=1.3, note=f"Note: {cities[0]} hotels are fully booked on some nights.")
        if kind == 1:  # no direct flight from the origin: a tight same-day connection through a hub
            city = rng.choice(["FLR", "KYO", "DPS"])
            return dict(spec=make_spec([city], nights=4, adults=2, max_city_nights=4, budget=LOOSE_BUDGET, **common),
                        injections=[], expected="feasible", factor=1.3, note="")
        cities = rng.sample(["PAR", "ROM", "AMS", "VIE"], 2)  # a museum that is closed on Mondays must be fitted in
        museum = next(a.id for a in inv.activities if a.city == cities[0] and a.tag == "museums")
        return dict(spec=make_spec(cities, nights=5, adults=2, budget=LOOSE_BUDGET, required_activity_ids=[museum],
                                   **common), injections=[], expected="feasible", factor=1.3, note="")
    cities = rng.sample(POOL, 3)  # tier I: deliberately impossible
    kind = k % 8
    base = make_spec(cities, nights=8, adults=2, budget=LOOSE_BUDGET, **common)
    if kind in (0, 1):
        return dict(spec=make_spec(rng.sample(POOL, 3 + kind), nights=8 + kind, adults=2, budget=LOOSE_BUDGET, **common),
                    injections=[], expected="infeasible", factor=0.6, note="budget far below the cheapest possible trip")
    if kind == 2:
        window = [(date(2027, 6, 1) + timedelta(i)).isoformat() for i in range(30)]
        return dict(spec=base, injections=[{"type": "sold_out", "city": cities[1], "dates": window}],
                    expected="infeasible", factor=1.0, note=f"{cities[1]} has no rooms at all")
    if kind == 3:
        short = base.model_copy(update={"return_latest": base.depart_earliest + timedelta(days=5)})
        return dict(spec=short, injections=[], expected="infeasible", factor=1.0, note="8 nights do not fit in the window")
    if kind == 4:
        return dict(spec=make_spec(rng.sample(POOL, 5), nights=9, adults=2, min_city_nights=3, budget=LOOSE_BUDGET,
                                   **common), injections=[], expected="infeasible", factor=1.0,
                    note="every city needs at least 3 nights")
    if kind == 5:
        return dict(spec=make_spec(["PRG", "VIE"], nights=6, adults=2, budget=LOOSE_BUDGET,
                                   required_activity_tags=["beaches"], **common), injections=[],
                    expected="infeasible", factor=1.0, note="there are no beach activities in these cities")
    if kind == 6:
        return dict(spec=make_spec(cities, nights=8, adults=2, budget=LOOSE_BUDGET, **{**common, "min_stars": 5}),
                    injections=[], expected="infeasible", factor=0.55, note="five-star hotels on a three-star budget")
    late = make_spec(cities, nights=8, adults=2, budget=LOOSE_BUDGET, **{**common, "depart": date(2027, 7, 20), "flex": 0})
    return dict(spec=late, injections=[], expected="infeasible", factor=1.0, note="no flights exist on those dates")


def generate(seed: int = SEED) -> list[Request]:
    rng, inv, out = random.Random(seed), load_default(), []
    names = {c.code: c.name for c in inv.cities}
    for tier, count in TIER_SIZES.items():
        for k in range(count):
            for _attempt in range(12):
                cand = _draw(rng, tier, inv, k)
                variant = apply_injections(inv, cand["injections"])
                spec: TripSpec = cand["spec"]
                if cand["expected"] == "feasible":
                    verdict, floor = decide(spec, variant)
                    if verdict != "feasible":
                        continue
                    spec, min_cost = spec.model_copy(update={"budget": _ceil_k(floor * cand["factor"])}), floor
                else:
                    if cand["factor"] < 1.0 and "budget" in cand["note"] or "stars" in cand["note"]:
                        verdict, floor = decide(spec, variant)
                        if verdict != "feasible":
                            continue
                        spec = spec.model_copy(update={"budget": _ceil_k(floor * cand["factor"])})
                    else:
                        spec = spec.model_copy(update={"budget": 900_000})
                    verdict, min_cost = decide(spec, variant)
                    if verdict != "infeasible":
                        continue
                out.append(Request(id=f"R{len(out) + 1:02d}", tier=tier, text=render_text(spec, names, cand["note"]),
                                   spec=spec, injections=cand["injections"], expected=cand["expected"],
                                   min_cost=min_cost, note=cand["note"]))
                break
            else:
                raise RuntimeError(f"could not draw a decidable {tier} request #{k}")
    return out


def save_requests(reqs: list[Request], path: Path = REQUESTS_PATH) -> None:
    path.write_text(json.dumps([r.model_dump(mode="json") for r in reqs], indent=1), encoding="utf-8")


def load_requests(path: Path = REQUESTS_PATH) -> list[Request]:
    return [Request.model_validate(r) for r in json.loads(path.read_text(encoding="utf-8"))]
