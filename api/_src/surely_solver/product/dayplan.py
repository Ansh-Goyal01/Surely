"""The day-by-day planner (spec 3.5): a timeline for every day, built on the verified itinerary.

Fixed blocks (flights, transfers, check-in/out, activities) come straight from the checked itinerary. Added blocks
(meal suggestions, travel between stops, free time) are placed only where nothing else is, so the plan has no overlaps
(`validate` proves it, and the activities keep the opening hours the checker's H4 already verified). Meals come from
the facts store and respect food needs; tips, weather and holidays carry a source and a date. Walking and transit
times are estimates from illustrative positions inside each city (A-P7-3).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.product import facts
from surely_solver.product.brief import Brief
from surely_solver.product.costs import _nightly_by_day
from surely_solver.product.labels import Labeler, travel_between

AIRPORT_BUFFER_MIN = 150  # be at the airport this long before departure (assumption A-P7-4)
CHECK_MIN = 30  # check-in and check-out take this long
MEAL_MIN = 70
MEALS = (("Lunch", time(12, 45)), ("Dinner", time(19, 45)))
MIN_FREE_MIN = 120
MARGIN = timedelta(minutes=10)
Kind = Literal["flight", "layover", "transfer", "checkin", "checkout", "activity", "meal", "travel", "free", "rest"]
FIXED: set[str] = {"flight", "layover", "transfer", "checkin", "checkout", "activity"}
DRESS_TAGS = {"museums", "history", "architecture"}


class Block(BaseModel):
    id: str
    kind: Kind
    start: datetime
    end: datetime
    title: str
    detail: str = ""
    city: str | None = None
    amount: int | None = None
    ref: str | None = None
    badge: Literal["booked", "book_ahead", "suggestion"] | None = None
    book_by: date | None = None
    source: dict[str, str] | None = None
    pos: tuple[float, float] | None = None  # illustrative (lat, lon) for the schematic map
    walk_km: float | None = None


class Tip(BaseModel):
    title: str
    text: str
    source: dict[str, str]


class Day(BaseModel):
    day_no: int
    date: date
    title: str
    cities: list[str]
    blocks: list[Block]
    weather: dict | None = None
    holidays: list[dict] = []
    tips: list[Tip] = []
    cost: int = 0
    walk_km: float = 0.0
    activities: int = 0


class DayPlan(BaseModel):
    days: list[Day]
    assumptions: list[str]
    violations: list[str] = []


def _span(a: datetime, b: datetime) -> tuple[datetime, datetime]:
    return (a, b)


def _overlaps(start: datetime, end: datetime, taken: list[tuple[datetime, datetime]]) -> bool:
    return any(start < e + MARGIN and end > s - MARGIN for s, e in taken)


def build_day_plan(itn: Itinerary, brief: Brief, cat: Catalog, lab: Labeler, *, today: date,
                   status: dict[str, str] | None = None) -> DayPlan:
    status = status or {}
    legs = sorted(itn.flights, key=lambda g: g.dep_local)
    if not legs:
        return DayPlan(days=[], assumptions=[])
    first, last = legs[0].dep_local.date(), max(g.arr_local.date() for g in legs)
    dates = [first + timedelta(i) for i in range((last - first).days + 1)]
    stay_night = {s.check_in + timedelta(i): s for s in itn.stays for i in range((s.check_out - s.check_in).days)}
    transfer = {(t.flight_id, t.kind): t for t in itn.transfers}
    veg = "vegetarian" in brief.food
    other_diet = [f for f in brief.food if f != "vegetarian"]
    cost_by_day = _nightly_by_day(itn, itn.travellers)

    def city_at(dt: datetime) -> str | None:
        """Where the traveller is at `dt` (None while in transit between a hotel and a plane)."""
        loc: str | None = legs[0].origin
        for g in legs:
            t_out = transfer.get((g.flight_id, "departure"))
            leave = g.dep_local - timedelta(minutes=AIRPORT_BUFFER_MIN + (t_out.duration_min if t_out else 0)) \
                if t_out else g.dep_local
            t_in = transfer.get((g.flight_id, "arrival"))
            arrive = g.arr_local + timedelta(minutes=t_in.duration_min if t_in else 0)
            if dt < leave:
                return loc
            if dt < arrive:
                return None
            loc = g.dest
        return loc

    days: list[Day] = []
    for n, d in enumerate(dates, start=1):
        blocks: list[Block] = []
        seq = 0

        def add(kind: Kind, start: datetime, end: datetime, title: str, **kw) -> Block:
            nonlocal seq
            seq += 1
            b = Block(id=f"{d.isoformat()}-{seq}", kind=kind, start=start, end=end, title=title, **kw)
            blocks.append(b)
            return b

        todays = [g for g in legs if g.dep_local.date() == d]
        for i, g in enumerate(todays):
            t_out = transfer.get((g.flight_id, "departure"))
            if t_out:  # leave the hotel, then the airport buffer
                go = g.dep_local - timedelta(minutes=AIRPORT_BUFFER_MIN + t_out.duration_min)
                add("transfer", go, go + timedelta(minutes=t_out.duration_min),
                    f"Transfer to {lab.city_name(g.origin)} airport", city=g.origin, amount=t_out.price,
                    detail=f"About {t_out.duration_min} min, leaving {AIRPORT_BUFFER_MIN} min of airport time.",
                    ref=g.flight_id)
            hrs, mins = divmod(int((cat.utc[g.flight_id][1] - cat.utc[g.flight_id][0]).total_seconds() // 60), 60)
            add("flight", g.dep_local, g.arr_local, f"Flight {lab.city_name(g.origin)} to {lab.city_name(g.dest)}",
                detail=f"Departs {g.dep_local:%H:%M}, arrives {g.arr_local:%H:%M} local time ({hrs} h {mins:02d} min in the air).",
                amount=g.price_per_pax * itn.travellers, ref=g.flight_id,
                badge="booked" if status.get(g.flight_id) == "confirmed" else None, city=g.origin)
            if i + 1 < len(todays) and todays[i + 1].origin == g.dest and (g.flight_id, "arrival") not in transfer:
                nxt = todays[i + 1]
                add("layover", g.arr_local, nxt.dep_local, f"Connection in {lab.city_name(g.dest)}",
                    detail="Change planes; the minimum connection time at this airport is respected.", city=g.dest)
            t_in = transfer.get((g.flight_id, "arrival"))
            if t_in:
                add("transfer", g.arr_local, g.arr_local + timedelta(minutes=t_in.duration_min),
                    f"Transfer to your {lab.city_name(g.dest)} hotel", city=g.dest, amount=t_in.price,
                    detail=f"About {t_in.duration_min} min by private car.", ref=g.flight_id)
        for s in itn.stays:
            h = cat.hotel[s.hotel_id]
            hotel_pos = lab.position("hotel", s.hotel_id, s.city)
            area = lab.hotel_area(s.hotel_id).replace("_", " ")
            if s.check_in == d:
                arr = next((g for g in legs if g.dest == s.city and g.arr_local.date() == d), None)
                t_in = transfer.get((arr.flight_id, "arrival")) if arr else None
                ready = arr.arr_local + timedelta(minutes=t_in.duration_min if t_in else 0) if arr else datetime.combine(d, h.checkin_time)
                at = max(ready, datetime.combine(d, h.checkin_time))
                add("checkin", at, at + timedelta(minutes=CHECK_MIN), f"Check in at {h.name}", city=s.city,
                    detail=f"{h.stars}★, {area}. Check-in opens {h.checkin_time:%H:%M}.", ref=s.hotel_id, pos=hotel_pos,
                    badge="booked" if status.get(s.hotel_id) == "confirmed" else None)
            if s.check_out == d:
                dep = next((g for g in legs if g.origin == s.city and g.dep_local.date() == d), None)
                t_out = transfer.get((dep.flight_id, "departure")) if dep else None
                limit = datetime.combine(d, h.checkout_time)
                if dep and t_out:
                    limit = min(limit, dep.dep_local - timedelta(minutes=AIRPORT_BUFFER_MIN + t_out.duration_min))
                add("checkout", limit - timedelta(minutes=CHECK_MIN), limit, f"Check out of {h.name}", city=s.city,
                    detail=f"Check-out by {h.checkout_time:%H:%M}.", ref=s.hotel_id, pos=hotel_pos)
        # activities
        day_acts = [a for a in itn.activities if a.day == d]
        hotel_today = stay_night.get(d)
        pos_prev = lab.position("hotel", hotel_today.hotel_id, hotel_today.city) if hotel_today else None
        for a in sorted(day_acts, key=lambda x: x.start_local):
            act = cat.activity[a.activity_id]
            label = lab.activity(a.activity_id)
            pos = lab.position("activity", a.activity_id, a.city)
            if pos_prev is not None:
                mins, mode, km = travel_between(pos_prev, pos)
                t_start = a.start_local - timedelta(minutes=mins)
                if not _overlaps(t_start, a.start_local, [(b.start, b.end) for b in blocks if b.kind in FIXED]):
                    add("travel", t_start, a.start_local, f"{'Walk' if mode == 'walk' else 'Metro or taxi'} to {label.name}",
                        city=a.city, detail=f"About {mins} min ({km} km, estimate).", walk_km=km if mode == "walk" else 0.0)
            book_by = a.day - timedelta(days=act.booking_cutoff_days)
            conf = status.get(a.activity_id) == "confirmed"
            holiday = facts.holidays(cat.city[a.city].country, a.day, a.day)
            extra = f" {holiday[0]['name']} is a public holiday: opening hours may differ." if holiday else ""
            add("activity", a.start_local, a.end_local, label.name, city=a.city, amount=a.price_per_pax * itn.travellers,
                detail=(f"Open {act.open_from:%H:%M} to {act.open_to:%H:%M} (synthetic hours). About {act.duration_min // 60} h "
                        f"{act.duration_min % 60:02d} min. Book by {book_by.day} {book_by:%b}." + extra),
                ref=a.activity_id, pos=pos, badge="booked" if conf else "book_ahead", book_by=book_by,
                source={"name": label.source_name, "url": label.source_url} if label.real else None)
            pos_prev = pos
        # meals
        taken = [(b.start, b.end) for b in blocks if b.kind in FIXED | {"travel"}]
        for i, (name, at) in enumerate(MEALS):
            start = datetime.combine(d, at)
            end = start + timedelta(minutes=MEAL_MIN)
            where = city_at(start)
            if where is None or where not in cat.city or where == brief.origin or _overlaps(start, end, taken):
                continue
            dishes = facts.dishes(where, vegetarian=veg)
            src = None
            if dishes:
                dish = dishes[(n + i) % len(dishes)]
                title, detail = f"{name}: try {dish['name']}", \
                    ("Usually vegetarian; confirm the ingredients when you order." if veg else "A local favourite.")
                src = {"name": dish["source_name"], "url": dish["source_url"]}
            elif veg:
                ph = facts.phrases(cat.city[where].country)
                phrase = next((p["local"] for p in (ph or {}).get("phrases", []) if p["english"] == "I am vegetarian"), "")
                title, detail = f"{name}: ask for vegetarian options", (f"Say: {phrase}" if phrase else "")
                src = {"name": ph["source_name"], "url": ph["source_url"]} if ph else None
            else:
                title, detail = f"{name}: eat locally", "Ask your hotel for a nearby recommendation."
            if other_diet:
                detail += f" Surely has no {', '.join(x.replace('_', ' ') for x in other_diet)} data for this city: tell the restaurant."
            add("meal", start, end, title, city=where, detail=detail.strip(), badge="suggestion", source=src)
            taken.append((start, end))
        # free time / rest day
        busy = sorted((b.start, b.end) for b in blocks)
        win_start, win_end = datetime.combine(d, time(9, 0)), datetime.combine(d, time(20, 0))
        cursor, gaps = win_start, []
        for s, e in busy:
            if s > cursor and (s - cursor) >= timedelta(minutes=MIN_FREE_MIN):
                gaps.append((cursor, s))
            cursor = max(cursor, e)
        if win_end > cursor and (win_end - cursor) >= timedelta(minutes=MIN_FREE_MIN):
            gaps.append((cursor, win_end))
        for s, e in gaps:
            where = city_at(s + (e - s) / 2)
            if where is None or where not in cat.city or where == brief.origin:
                continue
            rest = d in brief.rest_days
            add("rest" if rest else "free", s, e, "Rest day" if rest else f"Free time in {lab.city_name(where)}", city=where,
                detail="Nothing booked: sleep in, wander, or add something with the assistant.")
        blocks.sort(key=lambda b: (b.start, b.end))
        cities = [c for c in dict.fromkeys([g.origin for g in todays] + [g.dest for g in todays]
                                           + ([stay_night[d].city] if d in stay_night else [])) if c in cat.city]
        base = stay_night[d].city if d in stay_night else (cities[-1] if cities else None)
        if todays and len({g.dest for g in todays} | {g.origin for g in todays}) > 1:
            route = " → ".join(lab.city_name(c) for c in dict.fromkeys(
                [todays[0].origin, *[g.dest for g in todays]]) if c in cat.city)
            title = f"Day {n} · {route}"
        else:
            title = f"Day {n} · {lab.city_name(base)}" if base else f"Day {n}"
        weather_city = base if base in cat.city else None
        country = cat.city[base].country if base in cat.city else None
        hol = facts.holidays(country, d, d) if country else []
        days.append(Day(
            day_no=n, date=d, title=title, cities=cities, blocks=blocks,
            weather=facts.climate(weather_city, d) if weather_city else None, holidays=hol,
            tips=_tips(n, d, base, cat, day_acts, legs, lab), cost=cost_by_day.get(d, 0),
            walk_km=round(sum(b.walk_km or 0 for b in blocks), 2), activities=len(day_acts)))
    plan = DayPlan(days=days, assumptions=[
        f"Be at the airport {AIRPORT_BUFFER_MIN} minutes before departure (A-P7-4).",
        "Walking is 4.5 km/h and farther trips are metro or taxi at 15 km/h including waiting; distances are straight "
        "line x 1.3 between illustrative positions inside each city (A-P7-3).",
        "Meals are suggestions from sourced local dishes, not reservations. Opening hours, prices and availability of "
        "activities are synthetic."])
    return plan.model_copy(update={"violations": validate(plan, cat)})


def _tips(n: int, d: date, city: str | None, cat: Catalog, acts, legs, lab: Labeler) -> list[Tip]:
    if not city or city not in cat.city:
        return []
    country = cat.city[city].country
    pool = facts.guide_facts([city, country])
    tips: list[Tip] = []

    def take(f: dict) -> None:
        if len(tips) < 2 and all(t.title != f["title"] for t in tips):
            tips.append(Tip(title=f["title"], text=f["text"], source=facts.source_of(f)))

    arrival_here = any(g.dest == city and g.arr_local.date() == d for g in legs)
    if arrival_here:
        for f in pool:
            if f["section"] == "transport" and "irport" in f["title"]:
                take(f)
    if any(cat.activity[a.activity_id].tag in DRESS_TAGS for a in acts):
        for f in pool:
            if f["section"] == "packing":
                take(f)
    rotating = [f for f in pool if f["section"] in ("safety", "transport", "money") and "irport" not in f["title"]]
    if rotating:
        take(rotating[(n - 1) % len(rotating)])
    return tips


def validate(plan: DayPlan, cat: Catalog) -> list[str]:
    """Empty when the plan is sound: no overlapping fixed blocks and every activity inside its opening hours."""
    problems: list[str] = []
    for day in plan.days:
        real = [b for b in day.blocks if b.kind not in ("free", "rest")]
        for i, a in enumerate(real):
            if a.end <= a.start:
                problems.append(f"{day.date}: '{a.title}' ends before it starts")
            for b in real[i + 1:]:
                if a.start < b.end and b.start < a.end:
                    problems.append(f"{day.date}: '{a.title}' overlaps '{b.title}'")
            if a.kind == "activity" and a.ref:
                act = cat.activity[a.ref]
                if a.start.weekday() not in act.open_weekdays or a.start.time() < act.open_from or a.end.time() > act.open_to:
                    problems.append(f"{day.date}: '{a.title}' is outside its opening hours")
    return problems
