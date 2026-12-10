"""Costs and the money calendar (spec 3.7).

EXACT lines come from the inventory (flights, hotels, transfers, activities) and equal the itinerary total that the
checker verified (H12). ESTIMATED lines (food, local transport, visa fee, SIM) are labelled "estimate" with their basis:
the visa fee is the official EU figure converted at the ECB reference rate; food and local transport are Surely planning
assumptions (A-P7-5), not quotes. Anything without a sourced figure (insurance) is listed as not priced, never guessed.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.policies import item_policies
from surely_solver.product import facts
from surely_solver.product.brief import Brief
from surely_solver.product.labels import Labeler

Kind = Literal["exact", "estimate", "not_priced"]
SCHENGEN_COUNTRIES = {"FR", "IT", "ES", "NL", "AT", "CZ", "CH", "GR"}
FOOD_PER_PERSON_DAY = {"budget": 1800, "mid": 3200, "upscale": 6000}  # INR, planning assumption A-P7-5
LOCAL_TRANSPORT_PER_PERSON_DAY = 600  # INR, planning assumption A-P7-5
CHILD_FACTOR = 0.6  # children eat and travel for less (assumption A-P7-5)
VISA_FEE_EUR = {"adult": 90, "child_6_12": 45}  # official, EU Home Affairs (facts/guides.json)
SIM_EUR = 10  # "prepaid SIM card (EUR 10 upwards)", Wikivoyage: Italy


class CostLine(BaseModel):
    id: str
    group: str  # flights | hotels | transfers | activities | food | local_transport | visa | sim | insurance
    label: str
    city: str | None = None
    day: date | None = None
    amount: int
    kind: Kind
    basis: str = ""
    source: dict[str, str] | None = None


class CostBreakdown(BaseModel):
    lines: list[CostLine]
    exact_total: int
    estimate_total: int
    likely_total: int
    budget: int
    headroom: int  # budget minus the exact (bookable) total, which is what the hard rule H5 checks
    per_person: int
    by_group: dict[str, int]
    by_city: dict[str, int]
    by_day: dict[str, int]
    fx: dict[str, float]
    fx_date: str
    notes: list[str]


def _eur_to_inr(eur: float) -> int:
    rate = facts.fx().get("rates", {}).get("INR", 0.0)
    return round(eur * rate)


def _food_style(itn: Itinerary, cat: Catalog) -> str:
    stars = [cat.hotel[s.hotel_id].stars for s in itn.stays] or [3]
    avg = sum(stars) / len(stars)
    return "upscale" if avg >= 4.5 else "mid" if avg >= 3.5 else "budget"


def breakdown(itn: Itinerary, brief: Brief, cat: Catalog, labeler: Labeler) -> CostBreakdown:
    lines: list[CostLine] = []
    trav = itn.travellers
    for leg in itn.flights:
        lines.append(CostLine(
            id=leg.flight_id, group="flights", day=leg.dep_local.date(), city=leg.origin,
            label=f"Flight {labeler.city_name(leg.origin)} to {labeler.city_name(leg.dest)}",
            amount=leg.price_per_pax * trav, kind="exact",
            basis=f"₹{leg.price_per_pax:,} per traveller x {trav}, from the (synthetic) inventory"))
    for s in itn.stays:
        n = (s.check_out - s.check_in).days
        lines.append(CostLine(
            id=s.hotel_id, group="hotels", city=s.city, day=s.check_in, amount=s.total, kind="exact",
            label=f"{labeler.hotel_name(s.hotel_id)}, {n} night{'s' if n != 1 else ''}",
            basis=f"{s.rooms} room{'s' if s.rooms != 1 else ''}, nightly rates from the (synthetic) inventory"))
    for t in itn.transfers:
        lines.append(CostLine(
            id=f"transfer-{t.city}-{t.kind}", group="transfers", city=t.city, amount=t.price, kind="exact",
            label=f"{labeler.city_name(t.city)} airport {'arrival' if t.kind == 'arrival' else 'departure'} transfer",
            basis="private vehicle, from the (synthetic) inventory"))
    for a in itn.activities:
        lines.append(CostLine(
            id=a.activity_id, group="activities", city=a.city, day=a.day, amount=a.price_per_pax * trav, kind="exact",
            label=labeler.activity_name(a.activity_id),
            basis=f"₹{a.price_per_pax:,} per traveller x {trav}, from the (synthetic) inventory"))

    nights = sum((s.check_out - s.check_in).days for s in itn.stays)
    person_units = brief.adults + CHILD_FACTOR * brief.children
    style = _food_style(itn, cat)
    lines.append(CostLine(
        id="est-food", group="food", label=f"Food ({style} style), {nights} days", kind="estimate",
        amount=round(FOOD_PER_PERSON_DAY[style] * person_units * nights),
        basis=(f"Surely planning assumption: ₹{FOOD_PER_PERSON_DAY[style]:,} per adult per day, children at "
               f"{int(CHILD_FACTOR * 100)}%. Not a quote.")))
    lines.append(CostLine(
        id="est-local", group="local_transport", label=f"Local transport, {nights} days", kind="estimate",
        amount=round(LOCAL_TRANSPORT_PER_PERSON_DAY * person_units * nights),
        basis=f"Surely planning assumption: ₹{LOCAL_TRANSPORT_PER_PERSON_DAY} per adult per day. Not a quote."))

    countries = {cat.city[s.city].country for s in itn.stays}
    fx_date = facts.fx().get("rate_date", "")
    if countries & SCHENGEN_COUNTRIES and facts.fx():
        ages = brief.child_ages
        kids_discounted = sum(1 for a in ages if 6 <= a <= 12) if ages else brief.children
        eur = VISA_FEE_EUR["adult"] * brief.adults + VISA_FEE_EUR["child_6_12"] * kids_discounted
        src = facts.guide_facts(["SCHENGEN"], "entry_visa")
        lines.append(CostLine(
            id="est-visa", group="visa", label="Schengen visa fees", amount=_eur_to_inr(eur), kind="estimate",
            source=facts.source_of(src[1]) if len(src) > 1 else None,
            basis=(f"Official fee €{VISA_FEE_EUR['adult']} per adult and €{VISA_FEE_EUR['child_6_12']} per child "
                   f"aged 6 to 12, converted at the ECB reference rate of {fx_date}. The visa centre's service "
                   f"charge and children under 6 are not included.")))
        lines.append(CostLine(
            id="est-insurance", group="insurance", label="Travel medical insurance (needed for the visa)", amount=0,
            kind="not_priced", basis="No sourced price in Surely's facts store: get a quote. Minimum cover is €30,000."))
        lines.append(CostLine(
            id="est-sim", group="sim", label="Local SIM card", amount=_eur_to_inr(SIM_EUR * min(brief.adults, 2)),
            kind="estimate", basis="Prepaid SIM cards start at about €10 (Wikivoyage: Italy), one per adult up to two."))

    exact = sum(line.amount for line in lines if line.kind == "exact")
    est = sum(line.amount for line in lines if line.kind == "estimate")
    by_group: dict[str, int] = {}
    by_city: dict[str, int] = {}
    by_day: dict[str, int] = {}
    for line in lines:
        by_group[line.group] = by_group.get(line.group, 0) + line.amount
        if line.kind == "exact" and (line.city or line.group == "flights"):
            key = "flights" if line.group == "flights" else line.city  # a flight belongs to no single city
            by_city[key] = by_city.get(key, 0) + line.amount
    for d, amount in _nightly_by_day(itn, trav).items():
        by_day[d.isoformat()] = amount
    rates = facts.fx().get("rates", {})
    notes = ["Exact lines come from the synthetic inventory; estimates are labelled with their basis."]
    if exact != itn.total_cost:
        notes.append("The exact lines do not add up to the itinerary total: this is a bug and is reported, not hidden.")
    return CostBreakdown(
        lines=lines, exact_total=exact, estimate_total=est, likely_total=exact + est, budget=brief.budget,
        headroom=brief.budget - exact, per_person=round((exact + est) / max(1, trav)), by_group=by_group,
        by_city=by_city, by_day=by_day, fx={k: float(v) for k, v in rates.items()}, fx_date=fx_date, notes=notes)


def _nightly_by_day(itn: Itinerary, trav: int) -> dict[date, int]:
    """Bookable spend by calendar day: flights and activities on their day, hotel by night, transfers on flight days."""
    out: dict[date, int] = {}
    flight_day = {leg.flight_id: leg.dep_local.date() for leg in itn.flights}
    for leg in itn.flights:
        out[leg.dep_local.date()] = out.get(leg.dep_local.date(), 0) + leg.price_per_pax * trav
    for a in itn.activities:
        out[a.day] = out.get(a.day, 0) + a.price_per_pax * trav
    for s in itn.stays:
        for i, rate in enumerate(s.nightly_rates):
            d = s.check_in + timedelta(days=i)
            out[d] = out.get(d, 0) + rate * s.rooms
    for t in itn.transfers:
        d = flight_day.get(t.flight_id)
        if d:
            out[d] = out.get(d, 0) + t.price
    return dict(sorted(out.items()))


# ---- money calendar ------------------------------------------------------------------------------------------

class CalendarEvent(BaseModel):
    date: date
    kind: Literal["free_cancel_deadline", "committed", "departure"]
    item_id: str
    label: str
    amount: int
    penalty_after: int
    text: str


class RiskPoint(BaseModel):
    date: date
    at_risk: int  # what cancelling everything on that date would cost


class MoneyCalendar(BaseModel):
    today: date
    events: list[CalendarEvent]
    risk: list[RiskPoint]
    earliest_deadline: date | None
    max_at_risk: int
    summary: str


def _day(d: date) -> str:
    return f"{d.day} {d:%b}"


def money_calendar(itn: Itinerary, cat: Catalog, labeler: Labeler, today: date) -> MoneyCalendar:
    now = item_policies(itn, cat, today)
    events: list[CalendarEvent] = []
    for p in now:
        if p.kind == "flight":
            fl = cat.flight[p.item_id]
            name = f"Flight {labeler.city_name(fl.origin)} → {labeler.city_name(fl.dest)} on {fl.dep_local.day} {fl.dep_local:%b}"
        else:
            name = labeler.hotel_name(p.item_id) if p.kind == "stay" else labeler.activity_name(p.item_id)
        if p.free_until is None:
            events.append(CalendarEvent(
                date=today, kind="committed", item_id=p.item_id, label=name, amount=p.amount, penalty_after=p.amount,
                text=f"{name} cannot be cancelled for free: ₹{p.amount:,} is committed once it is booked."))
            continue
        after = next(q for q in item_policies(itn, cat, p.free_until + timedelta(days=1)) if q.item_id == p.item_id)
        verb = "departs" if p.kind == "flight" else "is on"
        events.append(CalendarEvent(
            date=p.free_until, kind="free_cancel_deadline", item_id=p.item_id, label=name, amount=p.amount,
            penalty_after=after.penalty_now,
            text=(f"Cancel {name} by {_day(p.free_until)} to avoid losing ₹{after.penalty_now:,}."
                  if p.kind != "flight" else f"{name}: free to cancel until it {verb} ({_day(p.free_until)})."
                  if p.free_until >= today else f"{name}: no longer free to cancel.")))
    events.sort(key=lambda e: (e.date, e.item_id))
    first_dep = min((leg.dep_local.date() for leg in itn.flights), default=today)
    marks = {today, first_dep} | {e.date + timedelta(days=1) for e in events if e.kind == "free_cancel_deadline"}
    risk = []
    for d in sorted(m for m in marks if today <= m <= first_dep):
        at = sum(q.penalty_now for q in item_policies(itn, cat, d) if not q.consumed)
        risk.append(RiskPoint(date=d, at_risk=at))
    deadlines = [e for e in events if e.kind == "free_cancel_deadline" and e.date >= today and
                 any(p.item_id == e.item_id and p.kind != "flight" for p in now)]
    earliest = min((e.date for e in deadlines), default=None)
    peak = max((r.at_risk for r in risk), default=0)
    summary = (f"First free-cancellation deadline: {_day(earliest)}. Money at risk rises from "
               f"₹{risk[0].at_risk:,} today to ₹{peak:,} at departure." if earliest and risk
               else "No hotel or activity in this trip can be cancelled for free from today.")
    return MoneyCalendar(today=today, events=events, risk=risk, earliest_deadline=earliest, max_at_risk=peak,
                         summary=summary)
