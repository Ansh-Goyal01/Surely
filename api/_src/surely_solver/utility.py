"""Utility score and flexibility count.

BOSS: the weights below ARE the product decision of what "best experience" means. They are a
sensible default, not a measured truth: tune them to taste. `rupees_per_point` is the price/
experience trade-off (how many rupees one utility point is worth to the traveller).
"""

from __future__ import annotations

from dataclasses import dataclass

from surely_models import Itinerary, TripSpec

from surely_solver.catalog import Catalog


@dataclass(frozen=True)
class Weights:
    interest_activity: int = 10  # activity whose tag is one of the traveller's interests
    other_activity: int = 3  # any other activity
    star_point: int = 4  # per hotel star, per visited city
    season_point: int = 2  # per point (0..10) of the city's seasonality in the travel month
    rupees_per_point: int = 1200  # price/experience trade-off (150 made "best" identical to "cheapest")
    flex_item_rupees: int = 4000  # what one free-cancellation item is worth in "most flexible"
    change_rupees: int = 3000  # repair: cost of changing one booked item (rebooking effort)


def season_month(spec: TripSpec) -> int:
    return spec.depart_earliest.month


def itinerary_utility(itn: Itinerary, cat: Catalog, spec: TripSpec, w: Weights = Weights()) -> int:
    score = 0
    for a in itn.activities:
        score += w.interest_activity if cat.activity[a.activity_id].tag in spec.interests else w.other_activity
    for s in itn.stays:
        score += cat.hotel[s.hotel_id].stars * w.star_point
        score += cat.city[s.city].season.get(season_month(spec), 5) * w.season_point
    return score


def free_cancellation_items(itn: Itinerary, cat: Catalog) -> int:
    hotels = sum(1 for s in itn.stays if hotel_is_flexible(cat, s.hotel_id))
    return hotels + sum(1 for leg in itn.flights if cat.flight[leg.flight_id].refundable)


def hotel_is_flexible(cat: Catalog, hotel_id: str) -> bool:
    h = cat.hotel[hotel_id]
    return (not h.non_refundable) and h.lcd_days_before > 0
