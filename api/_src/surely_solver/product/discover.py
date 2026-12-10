"""Discover (spec 3.2): trip IDEAS for a traveller who does not know where to go.

Ideas are city combinations ranked by the explainable destination score (interests, season, budget fit) and by how
compact the route is; each is then priced by a real quick solve, so the price shown is "from" a valid plan, not a guess.
"""

from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel

from surely_solver.engine import Engine
from surely_solver.planner import CPUS
from surely_solver.product import facts
from surely_solver.product.brief import Brief, BriefCity, money, to_spec
from surely_solver.product.diverse import _variant, activity_floor, city_order
from surely_solver.product.labels import Labeler
from surely_solver.recommend import recommend
from surely_solver.utility import Weights

REGIONS = {"europe": ["PAR", "ROM", "FLR", "BCN", "AMS", "PRG", "VIE", "IST"], "asia": ["DXB", "DPS", "KYO", "SIN"]}
REPEAT_PENALTY = 2.0  # discourages the same city in every idea
IDEA_LIMIT = 4


class Idea(BaseModel):
    id: str
    cities: list[str]
    names: list[str]
    nights: dict[str, int]
    why: list[str]
    price_from: int
    hours_in_air: float
    weather: str | None = None
    photos: list[str]


def _km(a, b) -> float:
    from surely_solver.product.labels import distance_km
    return distance_km((a.lat, a.lon), (b.lat, b.lon))


def _path_km(cat, origin: str, combo: tuple[str, ...]) -> float:
    best = float("inf")
    for perm in itertools.permutations(combo):
        stops = [origin, *perm, origin]
        best = min(best, sum(_km(cat.city[a], cat.city[b]) for a, b in zip(stops, stops[1:])))
    return best


def _split(nights: int, cities: list[str]) -> dict[str, int]:
    base, extra = divmod(nights, len(cities))
    return {c: base + (1 if i < extra else 0) for i, c in enumerate(cities)}


def discover(engine: Engine, brief: Brief, region: str | None, lab: Labeler, limit: int = IDEA_LIMIT) -> list[Idea]:
    cat = engine.cat
    pool = [c for c in (REGIONS.get(region or "") or [c.code for c in cat.inv.cities]) if c != brief.origin and c in cat.city]
    recs = {r.city: r for r in recommend(cat, origin=brief.origin, interests=brief.interests, month=brief.depart.month,
                                          travellers=brief.travellers, budget=brief.budget,
                                          nights=max(2, brief.nights // 3), limit=len(cat.inv.cities))}
    pool = [c for c in pool if c in recs]
    pool.sort(key=lambda c: -recs[c].score)
    k = 2 if brief.nights <= 5 else 4 if brief.nights >= 15 else 3
    k = min(k, len(pool))
    if k == 0:
        return []
    top = pool[:7]
    scored = [(sum(recs[c].score for c in combo) - _path_km(cat, brief.origin, combo) / 400.0, combo)
              for combo in itertools.combinations(top, k)]
    chosen: list[tuple[str, ...]] = []
    used: dict[str, int] = {}
    for _ in range(limit + 2):
        adj = [(s - REPEAT_PENALTY * sum(used.get(c, 0) for c in combo), combo) for s, combo in scored if combo not in chosen]
        if not adj:
            break
        _score, combo = max(adj)
        chosen.append(combo)
        for c in combo:
            used[c] = used.get(c, 0) + 1

    def price(combo: tuple[str, ...]) -> Idea | None:
        nights = _split(brief.nights, list(combo))
        b = brief.model_copy(update={"cities": [BriefCity(code=c) for c in combo], "must_do": [], "hotel_areas": {}})
        spec = to_spec(b, cat)
        out = _variant(spec, cat, Weights(), "cheapest", limit=0.7, workers=2, prune=True, floor=activity_floor(spec))
        itn = out.itinerary
        if itn is None or itn.total_cost > brief.budget:
            return None
        order = city_order(itn)
        hours = round(sum((cat.utc[g.flight_id][1] - cat.utc[g.flight_id][0]).total_seconds() for g in itn.flights) / 3600, 1)
        matched = {c: [i for i in brief.interests if i in cat.city[c].tags] for c in order}
        liked = sorted({i for v in matched.values() for i in v})
        why = []
        if liked:
            why.append(f"Matches {' and '.join(liked)}: " + ", ".join(
                f"{lab.city_name(c)} ({', '.join(v)})" for c, v in matched.items() if v))
        wx = facts.climate(order[0], brief.depart)
        weather = (f"{lab.city_name(order[0])} in mid-June is usually {round(wx['low_c'])} to {round(wx['high_c'])}°C, "
                   f"rain on about {wx['rainy_days_pct']}% of days") if wx else None
        why.append(f"{hours:g} hours in the air in total; the cheapest valid plan is {money(itn.total_cost)}")
        if weather:
            why.append(weather)
        return Idea(id="idea-" + "-".join(order), cities=order, names=[lab.city_name(c) for c in order],
                    nights={c: nights[c] for c in order}, why=why, price_from=itn.total_cost, hours_in_air=hours,
                    weather=weather, photos=order)

    with ThreadPoolExecutor(max_workers=min(4, CPUS)) as pool_:
        ideas = [i for i in pool_.map(price, chosen) if i is not None]
    return ideas[:limit]
