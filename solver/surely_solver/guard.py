"""Guard: which bookings does a disruption break, and how urgent is it?

Severity rules (deterministic, documented): departing within 2 days = critical; within 14 days or
more than INR 100,000 at risk = high; more than INR 30,000 at risk = medium; otherwise low.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from surely_models import Frozen, Itinerary

from surely_solver.catalog import Catalog
from surely_solver.disruption import Disruption, affected_items, describe
from surely_solver.policies import item_policies

Severity = Literal["low", "medium", "high", "critical"]
CRITICAL_DAYS, HIGH_DAYS = 2, 14
HIGH_MONEY, MEDIUM_MONEY = 100_000, 30_000


class Alert(Frozen):
    severity: Severity
    affected_items: list[str]
    days_to_departure: int
    money_at_risk: int
    reasons: list[str]


def severity_for(days: int, money: int) -> Severity:
    if days <= CRITICAL_DAYS:
        return "critical"
    if days <= HIGH_DAYS or money >= HIGH_MONEY:
        return "high"
    return "medium" if money >= MEDIUM_MONEY else "low"


def guard(itn: Itinerary, d: Disruption, cat: Catalog, now: date | None = None) -> Alert | None:
    now = now or d.at
    hit = affected_items(itn, d, cat)
    if not hit:
        return None
    amounts = {p.item_id: p.amount for p in item_policies(itn, cat, now)}
    money = sum(amounts.get(i, 0) for i in hit)
    first = min(leg.dep_local.date() for leg in itn.flights)
    days = (first - now).days
    return Alert(severity=severity_for(days, money), affected_items=hit, days_to_departure=days,
                 money_at_risk=money,
                 reasons=[f"{describe(d)} breaks {len(hit)} booked item(s)", f"{days} days to departure",
                          f"INR {money:,} at risk"])
