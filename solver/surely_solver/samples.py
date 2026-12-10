"""Ready-made TripSpecs used by tests, the CLI examples and the demo (all synthetic-inventory)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

from surely_models import CityRule, TripSpec


def make_spec(
    cities: Sequence[str] = ("PAR", "ROM", "BCN"),
    *,
    nights: int = 8,
    adults: int = 2,
    children: int = 0,
    depart: date = date(2027, 6, 10),
    flex: int = 0,
    budget: int = 450_000,
    interests: Sequence[str] = ("museums",),
    min_stars: int = 3,
    pace: str = "moderate",
    optional: Sequence[str] = (),
    min_city_nights: int = 1,
    max_city_nights: int = 5,
    origin: str = "DEL",
    **extra,
) -> TripSpec:
    """A request departing `depart` (+/- `flex` days) for exactly `nights` nights in total."""
    return TripSpec(
        adults=adults, children=children, origin=origin,
        depart_earliest=depart - timedelta(days=flex),
        return_latest=depart + timedelta(days=nights + flex),
        total_nights_min=nights, total_nights_max=nights,
        cities=[CityRule(code=c, must=c not in optional, min_nights=min_city_nights,
                         max_nights=max_city_nights) for c in cities],
        budget=budget, min_stars=min_stars, pace=pace, interests=list(interests), **extra)
