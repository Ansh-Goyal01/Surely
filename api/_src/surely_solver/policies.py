"""Cancellation policies and penalties, evaluated against each item's LCD at a given date.

Assumptions (docs/ASSUMPTIONS.md): a hotel is free to cancel until its last cancellation date
(LCD) = check-in minus `lcd_days_before`; after it, the penalty is the first night or the whole
stay; non-refundable stays always cost the whole stay. A non-refundable flight loses its whole
fare; a refundable one is free until departure. An activity is free until its booking cutoff.
Anything already consumed (past) cannot be recovered.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from surely_models import ActivityItem, FlightLeg, Frozen, Itinerary, StayItem

from surely_solver.catalog import Catalog


class ItemPolicy(Frozen):
    item_id: str  # flight id | hotel id | activity id
    kind: Literal["flight", "stay", "activity"]
    city: str | None = None
    label: str
    amount: int  # what the customer paid for it
    free_until: date | None  # last date it can be cancelled for free; None = never
    non_refundable: bool
    penalty_now: int  # what cancelling costs at the evaluation date
    consumed: bool = False


def flight_policy(cat: Catalog, leg: FlightLeg, travellers: int, now: date) -> ItemPolicy:
    f, amount = cat.flight[leg.flight_id], leg.price_per_pax * travellers
    consumed = leg.dep_local.date() < now
    penalty = amount if consumed else (0 if f.refundable else amount)
    return ItemPolicy(item_id=leg.flight_id, kind="flight", city=leg.origin,
                      label=f"{leg.origin}>{leg.dest} {leg.dep_local:%d %b %H:%M}", amount=amount,
                      free_until=leg.dep_local.date() if f.refundable else None,
                      non_refundable=not f.refundable, penalty_now=penalty, consumed=consumed)


def stay_policy(cat: Catalog, stay: StayItem, now: date) -> ItemPolicy:
    h = cat.hotel[stay.hotel_id]
    lcd = stay.check_in - timedelta(days=h.lcd_days_before)
    consumed = stay.check_in < now
    if consumed or h.non_refundable:
        penalty = stay.total
    elif now <= lcd:
        penalty = 0
    else:
        penalty = stay.nightly_rates[0] * stay.rooms if h.penalty_kind == "first_night" else stay.total
    return ItemPolicy(item_id=stay.hotel_id, kind="stay", city=stay.city,
                      label=f"{h.name}, {(stay.check_out - stay.check_in).days} nights", amount=stay.total,
                      free_until=None if h.non_refundable else lcd, non_refundable=h.non_refundable,
                      penalty_now=penalty, consumed=consumed)


def activity_policy(cat: Catalog, item: ActivityItem, travellers: int, now: date) -> ItemPolicy:
    a, amount = cat.activity[item.activity_id], item.price_per_pax * travellers
    cutoff = item.day - timedelta(days=a.booking_cutoff_days)
    consumed = item.day < now
    penalty = amount if consumed or now > cutoff else 0
    return ItemPolicy(item_id=item.activity_id, kind="activity", city=item.city, label=a.name, amount=amount,
                      free_until=cutoff, non_refundable=False, penalty_now=penalty, consumed=consumed)


def item_policies(itn: Itinerary, cat: Catalog, now: date) -> list[ItemPolicy]:
    out = [flight_policy(cat, leg, itn.travellers, now) for leg in itn.flights]
    out += [stay_policy(cat, s, now) for s in itn.stays]
    out += [activity_policy(cat, a, itn.travellers, now) for a in itn.activities]
    return out
