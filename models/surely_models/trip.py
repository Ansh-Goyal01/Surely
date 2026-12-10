"""Trip-level schemas: TripSpec, Itinerary, ProofCard (frozen after Phase 1) and RepairProposal."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from surely_models.domain import Frozen

Pace = Literal["relaxed", "moderate", "packed"]


class CityRule(Frozen):
    code: str
    must: bool = True
    min_nights: int = Field(1, ge=1)
    max_nights: int = Field(5, ge=1)


class Tag(Frozen):
    """A constraint is hard unless tagged soft with a weight."""

    kind: Literal["hard", "soft"] = "hard"
    weight: int = 0


class TripSpec(Frozen):
    adults: int = Field(ge=1)
    children: int = Field(0, ge=0)
    origin: str
    depart_earliest: date
    return_latest: date
    total_nights_min: int | None = None
    total_nights_max: int | None = None
    cities: list[CityRule] = Field(min_length=1)
    budget: int = Field(gt=0)
    currency: str = "INR"
    min_stars: int = Field(0, ge=0, le=5)
    pace: Pace = "moderate"
    interests: list[str] = []
    accessibility: list[str] = []
    required_activity_ids: list[str] = []
    required_activity_tags: list[str] = []
    tags: dict[str, Tag] = {}  # constraint name -> hard/soft tag; supported: "min_stars"

    @model_validator(mode="after")
    def _check(self) -> "TripSpec":
        if self.return_latest <= self.depart_earliest:
            raise ValueError("return_latest must be after depart_earliest")
        codes = [c.code for c in self.cities]
        if len(set(codes)) != len(codes):
            raise ValueError("duplicate city in cities")
        if self.origin in codes:
            raise ValueError("origin cannot be a destination city")
        for c in self.cities:
            if c.min_nights > c.max_nights:
                raise ValueError(f"{c.code}: min_nights > max_nights")
        return self

    @property
    def travellers(self) -> int:
        return self.adults + self.children


class FlightLeg(Frozen):
    flight_id: str
    origin: str
    dest: str
    dep_local: datetime
    arr_local: datetime
    price_per_pax: int


class StayItem(Frozen):
    hotel_id: str
    city: str
    check_in: date
    check_out: date
    rooms: int
    nightly_rates: list[int]  # per room
    total: int


class TransferItem(Frozen):
    city: str
    kind: Literal["arrival", "departure"]
    flight_id: str
    duration_min: int
    price: int  # total for the group (vehicles x unit price)


class ActivityItem(Frozen):
    activity_id: str
    city: str
    day: date
    start_local: datetime
    end_local: datetime
    price_per_pax: int


class ProofCheck(Frozen):
    id: str  # H1..H12, X1, X2
    name: str
    passed: bool
    detail: str
    values: dict[str, Any] = {}


class ProofCard(Frozen):
    checks: list[ProofCheck]

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def failed_ids(self) -> list[str]:
        return [c.id for c in self.checks if not c.passed]


class Itinerary(Frozen):
    id: str
    label: str  # cheapest | best_experience | most_flexible | repaired
    travellers: int
    flights: list[FlightLeg]
    stays: list[StayItem]
    transfers: list[TransferItem]
    activities: list[ActivityItem]
    total_cost: int
    utility: int
    free_cancellation_items: int
    proof: ProofCard | None = None


class ChangedItem(Frozen):
    kind: Literal["flight", "stay", "activity"]
    before: str | None
    after: str | None


class RepairProposal(Frozen):
    """Drafted in Phase 1, frozen after Phase 3 (decision D-010)."""

    kept: list[str]
    changed: list[ChangedItem]
    cancelled: list[str]
    penalties_paid: int
    price_delta: int
    change_count: int
    itinerary: Itinerary
    proof: ProofCard | None = None


class Relaxation(Frozen):
    label: str
    feasible: bool
    min_cost: int | None = None
    saving: int | None = None  # versus the unrelaxed request's cheapest plan, when that exists
