"""The synthetic book of trips the impact simulation runs on (seeded, SIMULATED)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from surely_models import TripSpec
from surely_solver.samples import make_spec

SEED = 20261107
POOL = ["PAR", "ROM", "FLR", "BCN", "AMS", "PRG", "VIE", "IST"]
INTERESTS = ["museums", "food", "history", "architecture", "nightlife"]
LOOSE_BUDGET = 5_000_000  # planning budget; the booked budget is set from the plan's real cost
BUDGET_HEADROOM = 1.15  # travellers booked with 15% headroom over the cheapest plan
# The synthetic inventory covers June 2027 only (docs/DECISIONS.md D-018), so departures fall in that month.
FIRST_DEPARTURE = date(2027, 6, 6)
LAST_DEPARTURE = date(2027, 6, 16)


@dataclass(frozen=True)
class TripRequest:
    trip_id: str
    spec: TripSpec  # planned with a loose budget; tightened after the cheapest plan is known


def generate_trips(count: int, seed: int = SEED) -> list[TripRequest]:
    """`count` trips of 2-4 cities, 5-10 nights, 1-4 adults, departing 6-16 June 2027."""
    rng = random.Random(seed)
    span = (LAST_DEPARTURE - FIRST_DEPARTURE).days
    trips = []
    for i in range(count):
        n_cities = rng.choice([2, 3, 3, 4])
        nights = rng.randint(max(5, n_cities * 2), 10)
        spec = make_spec(
            rng.sample(POOL, n_cities), nights=nights, adults=rng.randint(1, 4), budget=LOOSE_BUDGET,
            depart=date.fromordinal(FIRST_DEPARTURE.toordinal() + rng.randint(0, span)),
            interests=rng.sample(INTERESTS, 2), min_stars=rng.choice([0, 3, 3]),
            pace=rng.choice(["relaxed", "moderate", "packed"]), flex=rng.choice([0, 1]))
        trips.append(TripRequest(trip_id=f"T{i + 1:03d}", spec=spec))
    return trips


def booked_budget(cheapest_cost: int) -> int:
    """The budget the traveller booked with: the cheapest plan plus headroom, rounded up to 1,000."""
    return -(-int(cheapest_cost * BUDGET_HEADROOM) // 1000) * 1000
