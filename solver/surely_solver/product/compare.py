"""Compare (spec 3.4): three options as cards plus a side-by-side table, each with data-grounded reasons.

"Why this works for you" and "What you give up" are generated from the solver's numbers, the inventory and the sourced
facts store, never free-written, so every statement can be traced (spec section 4). Hard-rule counts use the
checker's H1 to H12; the proof card also carries two extra checks (X1, X2) that are shown on the proof card itself.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.policies import item_policies
from surely_solver.product import facts
from surely_solver.product.brief import Brief, money
from surely_solver.product.dayplan import build_day_plan
from surely_solver.product.diverse import city_order
from surely_solver.product.labels import AREA_TEXT, Labeler

TITLES = {"cheapest": "Smart saver", "best_experience": "Best experience", "most_flexible": "Most flexible"}
TAGLINES = {"cheapest": "The lowest price that still passes every rule",
            "best_experience": "Better hotels and more of what you like",
            "most_flexible": "Easiest to change: the most free cancellation"}
PRIORITY = {"cheapest": ("budget", "route", "cancel"), "best_experience": ("interests", "hotels", "weather"),
            "most_flexible": ("cancel", "budget", "interests")}


class Reason(BaseModel):
    text: str
    basis: str  # solver | inventory | the name of a sourced fact


class OptionCard(BaseModel):
    label: str
    title: str
    tagline: str
    itinerary_id: str
    total: int
    per_person: int
    route: list[dict]
    hotel_tier: str
    hotel_areas: list[str]
    early_flights: int
    travel_hours: float
    walk_km_per_day: float
    free_items: int
    cancel_items: int
    earliest_deadline: date | None
    activities: int
    interest_matches: int
    checks_passed: int
    checks_total: int
    why: list[Reason]
    give_up: str
    differs: list[str]


class Row(BaseModel):
    key: str
    label: str
    values: list[str]
    best: int | None = None  # index of the best value, when "best" is meaningful


class Comparison(BaseModel):
    cards: list[OptionCard]
    rows: list[Row]
    note: str


def _hours(itn: Itinerary, cat: Catalog) -> float:
    return round(sum((cat.utc[leg.flight_id][1] - cat.utc[leg.flight_id][0]).total_seconds() for leg in itn.flights) / 3600, 1)


def _earliest(itn: Itinerary, cat: Catalog, today: date) -> tuple[int, int, date | None]:
    pols = item_policies(itn, cat, today)
    free = [p for p in pols if not p.non_refundable and p.free_until and p.free_until >= today and not p.consumed]
    stay_deadlines = [p.free_until for p in free if p.kind == "stay"]
    return len(free), len(pols), (min(stay_deadlines) if stay_deadlines else None)


def _tier(itn: Itinerary, cat: Catalog) -> str:
    stars = [cat.hotel[s.hotel_id].stars for s in itn.stays]
    return f"{sum(stars) / len(stars):.1f}★ average" if stars else "no hotels"


def _facts(itn: Itinerary, brief: Brief, cat: Catalog, lab: Labeler, today: date) -> dict[str, Reason | None]:
    nflex, ntot, deadline = _earliest(itn, cat, today)
    hotels = [cat.hotel[s.hotel_id] for s in itn.stays]
    flexible_hotels = [h for h in hotels if not h.non_refundable and h.lcd_days_before > 0]
    first_city = itn.stays[0].city if itn.stays else None
    wx = facts.climate(first_city, itn.stays[0].check_in) if first_city and itn.stays else None
    matches = sum(1 for a in itn.activities if cat.activity[a.activity_id].tag in brief.interests)
    out: dict[str, Reason | None] = {}
    out["budget"] = Reason(text=f"{money(brief.budget - itn.total_cost)} under your {money(brief.budget)} budget",
                           basis="solver") if itn.total_cost <= brief.budget else None
    out["interests"] = Reason(text=f"{matches} of {len(itn.activities)} planned activities match what you like "
                                   f"({', '.join(brief.interests)})", basis="solver") if matches and brief.interests else None
    if hotels and deadline:
        which = "Every hotel is" if len(flexible_hotels) == len(hotels) else f"{len(flexible_hotels)} of {len(hotels)} hotels are"
        out["cancel"] = Reason(text=f"{which} free to cancel until {deadline.day} {deadline:%b}", basis="inventory") \
            if flexible_hotels else None
    out["hotels"] = Reason(text=f"Hotels average {_tier(itn, cat)[:3]}★ across {len(hotels)} stay{'s' if len(hotels) != 1 else ''}",
                           basis="inventory") if hotels else None
    if wx:
        out["weather"] = Reason(
            text=(f"{lab.city_name(first_city)} in mid-June is usually {round(wx['low_c'])} to {round(wx['high_c'])}°C, with "
                  f"rain on about {wx['rainy_days_pct']}% of days"), basis=wx["source"]["name"])
    out["route"] = Reason(text=f"Only {len(itn.flights)} flights and {_hours(itn, cat)} hours in the air", basis="inventory")
    return out


def _give_up(card: OptionCard, others: list[OptionCard]) -> str:
    if not others:
        return "Nothing major: it is the only option that satisfies every rule."
    gaps: list[tuple[float, str]] = []
    cheapest = min(others + [card], key=lambda c: c.total)
    if card.total > cheapest.total:
        gaps.append(((card.total - cheapest.total) / card.total, f"{money(card.total - cheapest.total)} more than {cheapest.title}"))
    most_acts = max(others, key=lambda c: c.activities)
    if card.activities < most_acts.activities:
        gaps.append(((most_acts.activities - card.activities) / max(1, most_acts.activities),
                     f"{most_acts.activities - card.activities} fewer planned activities than {most_acts.title}"))
    flexiest = max(others, key=lambda c: c.free_items)
    if card.free_items < flexiest.free_items:
        gaps.append(((flexiest.free_items - card.free_items) / max(1, flexiest.cancel_items),
                     f"{flexiest.free_items - card.free_items} fewer free-cancellation items than {flexiest.title}"))
    shortest = min(others + [card], key=lambda c: c.travel_hours)
    if card.travel_hours > shortest.travel_hours + 1:
        gaps.append(((card.travel_hours - shortest.travel_hours) / card.travel_hours,
                     f"{card.travel_hours - shortest.travel_hours:.1f} more hours in the air than {shortest.title}"))
    if not gaps:
        return "Nothing major compared with the other options."
    return "You give up: " + max(gaps)[1] + "."


def compare(options: list[tuple[Itinerary, list[str]]], brief: Brief, cat: Catalog, lab: Labeler, *,
            today: date) -> Comparison:
    cards: list[OptionCard] = []
    for itn, differs in options:
        plan = build_day_plan(itn, brief, cat, lab, today=today)
        nflex, ntot, deadline = _earliest(itn, cat, today)
        hard = [c for c in (itn.proof.checks if itn.proof else []) if c.id.startswith("H")]
        pool = _facts(itn, brief, cat, lab, today)
        picks: list[Reason] = []
        for key in (*PRIORITY.get(itn.label, ()), "budget", "interests", "cancel", "hotels", "weather", "route"):
            r = pool.get(key)
            if r is not None and all(r.text != p.text for p in picks) and len(picks) < 3:
                picks.append(r)
        walking = [d.walk_km for d in plan.days if d.activities]
        cards.append(OptionCard(
            label=itn.label, title=TITLES.get(itn.label, itn.label), tagline=TAGLINES.get(itn.label, ""),
            itinerary_id=itn.id, total=itn.total_cost, per_person=round(itn.total_cost / max(1, itn.travellers)),
            route=[{"city": s.city, "name": lab.city_name(s.city), "nights": (s.check_out - s.check_in).days,
                    "stars": cat.hotel[s.hotel_id].stars} for s in sorted(itn.stays, key=lambda s: s.check_in)],
            hotel_tier=_tier(itn, cat),
            hotel_areas=sorted({AREA_TEXT[lab.hotel_area(s.hotel_id)] for s in itn.stays}),
            early_flights=sum(1 for g in itn.flights if g.dep_local.hour < 8), travel_hours=_hours(itn, cat),
            walk_km_per_day=round(sum(walking) / len(walking), 1) if walking else 0.0, free_items=nflex, cancel_items=ntot,
            earliest_deadline=deadline, activities=len(itn.activities),
            interest_matches=sum(1 for a in itn.activities if cat.activity[a.activity_id].tag in brief.interests),
            checks_passed=sum(c.passed for c in hard), checks_total=len(hard), why=picks, give_up="", differs=differs))
    cards = [c.model_copy(update={"give_up": _give_up(c, [o for o in cards if o is not c])}) for c in cards]

    def row(key: str, label: str, vals: list[str], best: int | None = None) -> Row:
        return Row(key=key, label=label, values=vals, best=best)

    low = lambda xs: xs.index(min(xs)) if len(set(xs)) > 1 else None  # noqa: E731
    high = lambda xs: xs.index(max(xs)) if len(set(xs)) > 1 else None  # noqa: E731
    rows = [
        row("total", "Total cost", [money(c.total) for c in cards], low([c.total for c in cards])),
        row("per_person", "Per person", [money(c.per_person) for c in cards], low([c.per_person for c in cards])),
        row("route", "Route", [" → ".join(r["name"] for r in c.route) for c in cards]),
        row("nights", "Nights per city", [", ".join(f"{r['name']} {r['nights']}" for r in c.route) for c in cards]),
        row("hotels", "Hotels", [f"{c.hotel_tier} · {', '.join(c.hotel_areas)}" for c in cards]),
        row("early", "Early flights (before 8:00)", [str(c.early_flights) for c in cards], low([c.early_flights for c in cards])),
        row("hours", "Hours in the air", [f"{c.travel_hours:g} h" for c in cards], low([c.travel_hours for c in cards])),
        row("walk", "Walking on activity days (estimate)", [f"{c.walk_km_per_day:g} km" for c in cards], low([c.walk_km_per_day for c in cards])),
        row("cancel", "Free to cancel today", [f"{c.free_items} of {c.cancel_items} items" + (
            f", until {c.earliest_deadline.day} {c.earliest_deadline:%b}" if c.earliest_deadline else "") for c in cards],
            high([c.free_items for c in cards])),
        row("acts", "Planned activities", [f"{c.activities} ({c.interest_matches} match your interests)" for c in cards],
            high([c.activities for c in cards])),
        row("checks", "Hard rules passed", [f"{c.checks_passed}/{c.checks_total}" for c in cards]),
    ]
    return Comparison(cards=cards, rows=rows,
                      note="Prices, hotels and availability are synthetic. Walking is an estimate from illustrative positions.")
