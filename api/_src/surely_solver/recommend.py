"""Light, explainable destination ranking from interests, seasonality, price signals and budget.

score = 4 x (interests matched) + season/2 (0..5) + budget fit (3 comfortable, 1 stretch, 0 over).
Every number it shows comes from the synthetic inventory, and every ranking carries its reasons.
"""

from __future__ import annotations

import math
from collections import defaultdict

from surely_models import Frozen

from surely_solver.catalog import Catalog


class Recommendation(Frozen):
    city: str
    name: str
    country: str
    score: float
    reasons: list[str]
    est_trip_cost: int  # flights + hotel + transfers for `nights` nights (synthetic inventory)


def _avg_prices(cat: Catalog) -> dict[tuple[str, str], float]:
    sums: dict[tuple[str, str], list[int]] = defaultdict(list)
    for f in cat.inv.flights:
        sums[(f.origin, f.dest)].append(f.price)
    return {k: sum(v) / len(v) for k, v in sums.items()}


def _fare(avg: dict[tuple[str, str], float], cat: Catalog, origin: str, city: str) -> tuple[float, str]:
    if (origin, city) in avg:
        return avg[(origin, city)], "direct"
    via = [(avg[(origin, h)] + avg[(h, city)], h) for h in cat.hubs if (origin, h) in avg and (h, city) in avg]
    if not via:
        return float("inf"), "no route"
    price, hub = min(via)
    return price, f"via {hub}"


def recommend(cat: Catalog, *, origin: str, interests: list[str], month: int, travellers: int, budget: int,
              nights: int = 4, limit: int = 6) -> list[Recommendation]:
    avg, rooms = _avg_prices(cat), math.ceil(travellers / 2)
    out: list[Recommendation] = []
    for city in cat.inv.cities:
        if city.code == origin:
            continue
        fare, route = _fare(avg, cat, origin, city.code)
        rates = [sum(h.rate.values()) / len(h.rate) for h in cat.hotels_by_city[city.code] if h.stars in (3, 4)]
        if fare == float("inf") or not rates:
            continue
        transfer = cat.transfer[city.code].price * 2 if city.code in cat.transfer else 0
        est = int(2 * fare * travellers + (sum(rates) / len(rates)) * rooms * nights + transfer)
        matched = [i for i in interests if i in city.tags]
        season = city.season.get(month, 5)
        fit = 3 if est <= budget * 0.5 else 1 if est <= budget else 0
        reasons = [f"matches: {', '.join(matched)}" if matched else "no direct interest match",
                   f"season {season}/10 in month {month}",
                   f"flight from {origin}: about INR {int(fare):,} per person ({route})",
                   ("fits the budget comfortably" if fit == 3 else "a stretch for the budget" if fit == 1
                    else f"over budget for {nights} nights")]
        out.append(Recommendation(city=city.code, name=city.name, country=city.country,
                                  score=round(4 * len(matched) + season / 2 + fit, 1), reasons=reasons, est_trip_cost=est))
    return sorted(out, key=lambda r: (-r.score, r.est_trip_cost))[:limit]
