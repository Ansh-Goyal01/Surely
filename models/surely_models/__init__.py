"""Shared data types for Surely. Types only: no constraint logic, and no imports of
surely_solver or surely_checker (decision D-005)."""

from surely_models.domain import (
    Activity,
    City,
    Flight,
    Frozen,
    Hotel,
    Inventory,
    Transfer,
)
from surely_models.trip import (
    ActivityItem,
    ChangedItem,
    CityRule,
    FlightLeg,
    Itinerary,
    ProofCard,
    ProofCheck,
    RepairProposal,
    Relaxation,
    StayItem,
    Tag,
    TransferItem,
    TripSpec,
)

__all__ = [
    "Activity", "ActivityItem", "ChangedItem", "City", "CityRule", "Flight", "FlightLeg",
    "Frozen", "Hotel", "Inventory", "Itinerary", "ProofCard", "ProofCheck", "Relaxation",
    "RepairProposal", "StayItem", "Tag", "Transfer", "TransferItem", "TripSpec",
]
