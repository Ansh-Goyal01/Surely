"""The traveller's side of a watched trip (the direct-to-traveller app).

- `traveller_view`: the trip as the traveller should see it: live flight times, hotels with
  confirmation numbers, what is next, the decisions that are theirs, and the money credited back.
- `suggestions`: "what should we do in Barcelona on Tuesday afternoon?" Activities that fit the free
  time the traveller actually has, ranked by their interests, each one proved against the whole plan
  (opening hours, inside the stay, no overlaps, flights) before it is shown.
- `add_activity`: book a suggestion through the TBO Sightseeing API; the agent earns a markup.
- `ask`: answers about the booking from the booking record only. No LLM: cheap, instant and never
  invents a time or a confirmation number. Anything else goes to the agent.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from surely_models import ActivityItem, Itinerary, TripSpec

from surely_solver.watch.engine import Watch, _d, _money

STEP_MIN = 30
MAX_CANDIDATES = 12


def _days(trip: dict) -> list[date]:
    start, end = _d(trip["departure"]), _d(trip["return"])
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def traveller_view(w: Watch, trip_id: str) -> dict[str, Any]:
    trip = w.trip(trip_id)
    now = w.now()
    cat = w.engine.cat
    itn = w._overlay(trip)  # noqa: SLF001 - live times are the point of this view
    active = [i for i in trip["items"] if i["status"] == "active"]
    by_flight = {i["ref"]: i for i in active if i["kind"] == "flight"}
    by_stay = {(i["ref"], i["check_in"]): i for i in active if i["kind"] == "stay"}
    days: list[dict] = []
    for day in _days(trip):
        ev: list[dict] = []
        for leg in itn.flights:
            if leg.dep_local.date() == day:
                it = by_flight.get(leg.flight_id, {})
                moved = it.get("planned_dep") and it.get("dep") != it.get("planned_dep")
                ev.append({"at": leg.dep_local.isoformat(), "kind": "flight", "title": f"Fly {cat.city[leg.origin].name} → {cat.city[leg.dest].name}",
                           "detail": f"{leg.dep_local:%H:%M} → {leg.arr_local:%H:%M} · PNR {it.get('pnr', '—')}" + (" · new time" if moved else ""),
                           "changed": bool(moved)})
        for st in itn.stays:
            h = cat.hotel[st.hotel_id]
            it = by_stay.get((st.hotel_id, st.check_in.isoformat()), {})
            if st.check_in == day:
                landing = [leg.arr_local + timedelta(hours=1) for leg in itn.flights if leg.dest == st.city and leg.arr_local.date() == day]
                at = max([datetime.combine(day, h.checkin_time), *landing])
                ev.append({"at": at.isoformat(), "kind": "checkin", "title": f"Check in: {h.name}",
                           "detail": f"{h.stars}★ · from {h.checkin_time:%H:%M} · confirmation {it.get('confirmation', '—')}"})
            if st.check_out == day:
                leaving = [leg.dep_local - timedelta(hours=3) for leg in itn.flights if leg.origin == st.city and leg.dep_local.date() == day]
                at = min([datetime.combine(day, h.checkout_time), *leaving])
                ev.append({"at": at.isoformat(), "kind": "checkout", "title": f"Check out: {h.name}",
                           "detail": f"by {at:%H:%M}" + (" (3 hours before your flight)" if leaving and at < datetime.combine(day, h.checkout_time) else "")})
        for a in itn.activities:
            if a.day == day:
                ev.append({"at": a.start_local.isoformat(), "kind": "activity", "title": cat.activity[a.activity_id].name,
                           "detail": f"{a.start_local:%H:%M}–{a.end_local:%H:%M}"})
        ev.sort(key=lambda e: e["at"])
        city = next((cat.city[s.city].name for s in itn.stays if s.check_in <= day < s.check_out), None)
        days.append({"date": day.isoformat(), "city": city, "events": ev})
    upcoming = [e for d in days for e in d["events"] if e["at"] >= now.isoformat()]
    issues = w.issues(trip_id)
    mine = [i for i in issues if i["status"] == "open" and i["needs"] == "traveller"]
    credits = sum(i["money"].get("split", {}).get("traveller", 0) for i in issues
                  if i["kind"] == "price_drop" and i["status"] in ("approved", "auto_applied"))
    to_go = (_d(trip["departure"]) - now.date()).days
    status = ("Home. Hope it was wonderful." if trip["status"] == "completed"
              else f"{to_go} days to go" if to_go > 0 else "Travelling")
    return {"id": trip["id"], "name": trip["name"], "agent": trip["agent"], "status": status, "trip_status": trip["status"],
            "now": now.isoformat(), "route": [cat.city[c["code"]].name for c in trip["spec"]["cities"]],
            "departure": trip["departure"], "return": trip["return"], "travellers": itn.travellers,
            "next": upcoming[0] if upcoming else None, "days": days, "decisions": mine,
            "credits": credits, "messages": [m for m in trip["messages"] if m["to"] == "traveller"][::-1],
            "handled_for_you": sum(i["status"] in ("approved", "auto_applied") and i["kind"] not in ("deadline",) for i in issues),
            "cities": [c["code"] for c in trip["spec"]["cities"]]}


def _busy(itn: Itinerary, day: date) -> list[tuple[datetime, datetime]]:
    """Times on `day` the traveller is already committed: flights (with airport time), activities."""
    out = []
    for leg in itn.flights:
        if leg.dep_local.date() == day:
            out.append((leg.dep_local - timedelta(hours=3), leg.dep_local))
        if leg.arr_local.date() == day:
            out.append((leg.arr_local, leg.arr_local + timedelta(hours=2)))
    for a in itn.activities:
        if a.day == day:
            out.append((a.start_local - timedelta(minutes=30), a.end_local + timedelta(minutes=30)))
    return out


def suggestions(w: Watch, trip_id: str, limit_per_day: int = 2) -> list[dict]:
    trip = w.trip(trip_id)
    now = w.now()
    cat = w.engine.cat
    itn = w._overlay(trip)  # noqa: SLF001
    spec = TripSpec.model_validate(trip["spec"])
    interests = set(spec.interests)
    booked = {a.activity_id for a in itn.activities}
    offered: set[str] = set()
    # only failures the new activity would introduce count (an open airline issue must not hide every idea)
    base = {c.id for c in w.engine.checker.check(itn, spec.model_copy(update={"budget": 10**12})).checks if not c.passed}
    out: list[dict] = []
    for st in itn.stays:
        for k in range((st.check_out - st.check_in).days + 1):
            day = st.check_in + timedelta(days=k)
            if day < now.date():
                continue
            busy = _busy(itn, day)
            cands = [a for a in cat.activities_by_city.get(st.city, []) if a.id not in booked and a.id not in offered
                     and day.weekday() in a.open_weekdays and (day - now.date()).days >= a.booking_cutoff_days]
            cands.sort(key=lambda a: (a.tag not in interests, a.price))
            found = 0
            for a in cands[:MAX_CANDIDATES]:
                t = datetime.combine(day, a.open_from)
                last = datetime.combine(day, a.open_to) - timedelta(minutes=a.duration_min)
                while t <= last and found < limit_per_day:
                    end = t + timedelta(minutes=a.duration_min)
                    if not any(t < b1 and end > b0 for b0, b1 in busy):
                        item = ActivityItem(activity_id=a.id, city=a.city, day=day, start_local=t, end_local=end, price_per_pax=a.price)
                        cand = itn.model_copy(update={"activities": [*itn.activities, item],
                                                      "total_cost": itn.total_cost + a.price * itn.travellers})
                        card = w.engine.checker.check(cand, spec.model_copy(update={"budget": max(spec.budget, cand.total_cost)}))
                        timing = [c for c in card.checks if c.id in ("H4", "H1", "H2", "H3") and not c.passed and c.id not in base]
                        if not timing:
                            why = "matches your interests" if a.tag in interests else f"{'an' if a.tag[0] in 'aeiou' else 'a'} {a.tag} pick"
                            free = "a free day" if not any(x.day == day for x in itn.activities) else "fits around your plans"
                            out.append({"activity_id": a.id, "name": a.name, "tag": a.tag, "city": cat.city[a.city].name,
                                        "day": day.isoformat(), "start": t.isoformat(), "end": end.isoformat(),
                                        "price_per_pax": a.price, "total": a.price * itn.travellers,
                                        "why": f"{why}; {free}"})
                            offered.add(a.id)
                            found += 1
                            break
                    t += timedelta(minutes=STEP_MIN)
                if found >= limit_per_day:
                    break
    return out


def add_activity(w: Watch, trip_id: str, activity_id: str, day: str, start: str, by: str = "traveller") -> dict:
    with w.lock:
        trip = w.trip(trip_id)
        now = w.now()
        cat = w.engine.cat
        a = cat.activity[activity_id]
        itn = Itinerary.model_validate(trip["itinerary"])
        spec = TripSpec.model_validate(trip["spec"])
        t0 = datetime.fromisoformat(start)
        item = ActivityItem(activity_id=a.id, city=a.city, day=_d(day), start_local=t0,
                            end_local=t0 + timedelta(minutes=a.duration_min), price_per_pax=a.price)
        cand = itn.model_copy(update={"activities": [*itn.activities, item], "total_cost": itn.total_cost + a.price * itn.travellers})
        spec2 = spec.model_copy(update={"budget": max(spec.budget, cand.total_cost)})
        overlay = w._overlay(trip | {"itinerary": cand.model_dump(mode="json")})  # noqa: SLF001
        base = {c.id for c in w.engine.checker.check(w._overlay(trip), spec2).checks if not c.passed}  # noqa: SLF001
        card = w.engine.checker.check(overlay, spec2)
        failed = [c for c in card.checks if c.id in ("H1", "H2", "H3", "H4") and not c.passed and c.id not in base]
        if failed:
            raise ValueError(f"{a.name} no longer fits: {failed[0].detail}")
        booked = w._book_activity(item, itn.travellers)  # noqa: SLF001
        trip["items"].insert(len([i for i in trip["items"] if i["status"] == "active"]), booked)
        trip["itinerary"] = cand.model_dump(mode="json")
        trip["spec"] = spec2.model_dump(mode="json")
        markup = int(booked["paid"] * w.rules.agent_markup_pct)
        w._ledger(trip, now, "paid", booked["paid"], f"booked {booked['label']}")  # noqa: SLF001
        w._ledger(trip, now, "upsell", booked["paid"], f"activity sold: {a.name}")  # noqa: SLF001
        w._ledger(trip, now, "agent_markup", markup, "agent markup on the activity")  # noqa: SLF001
        w._log(trip, now, f"{by.capitalize()} added {a.name} on {_d(day):%d %b} at {t0:%H:%M} ({_money(booked['paid'])}).", "money")  # noqa: SLF001
        w._message(trip, now, "traveller", f"Booked: {a.name}, {_d(day):%a %d %b} at {t0:%H:%M}. Ticket ref #{booked['booking_id']}.")  # noqa: SLF001
        w._save(trip)  # noqa: SLF001
        return booked


def ask(w: Watch, trip_id: str, question: str) -> dict:
    """Answer from the booking record, or hand the question to the agent. Never guesses."""
    view = traveller_view(w, trip_id)
    trip = w.trip(trip_id)
    q = question.lower()
    active = [i for i in trip["items"] if i["status"] == "active"]
    flights = sorted((i for i in active if i["kind"] == "flight"), key=lambda i: i["dep"])
    stays = sorted((i for i in active if i["kind"] == "stay"), key=lambda i: i["check_in"])
    now = view["now"]
    answer: str | None = None
    off_record = ("restaurant", "eat", "vegetarian", "food", "recommend", "near", "weather", "visa", "insurance", "shopping", "doctor")
    if any(k in q for k in off_record):
        pass  # not in the booking record: the agent answers
    elif any(k in q for k in ("pnr", "confirmation", "reference", "booking number")):
        answer = "; ".join([f"{i['origin']}→{i['dest']} PNR {i['pnr']}" for i in flights] +
                           [f"{i['label'].split(',')[0]} {i['confirmation']}" for i in stays])
    elif any(k in q for k in ("flight", "fly", "plane", "airport", "leave", "depart")):
        nxt = next((i for i in flights if i["dep"] >= now), None)
        if nxt:
            dep = datetime.fromisoformat(nxt["dep"])
            moved = nxt["dep"] != nxt.get("planned_dep")
            answer = (f"Your next flight is {nxt['origin']} → {nxt['dest']} on {dep:%a %d %b}, leaving at {dep:%H:%M} "
                      f"(PNR {nxt['pnr']})." + (" The airline changed this time; everything else was re-checked and still fits." if moved else ""))
        else:
            answer = "You have no more flights on this trip."
    elif any(k in q for k in ("my hotel", "which hotel", "what hotel", "staying", "where do we sleep", "check in", "check-in", "checkin", "room")):
        nxt = next((i for i in stays if i["check_out"] > now[:10]), None)
        if nxt:
            answer = f"{nxt['label']}. Confirmation {nxt['confirmation']}."
        else:
            answer = "You have no more hotel nights on this trip."
    elif any(k in q for k in ("cancel", "refund")):
        free = [i for i in stays if i.get("lcd") and i["lcd"] >= now[:10]]
        answer = ("Free cancellation still applies to: " + "; ".join(f"{i['label'].split(',')[0]} until {_d(i['lcd']):%d %b}" for i in free)
                  + ". Flights follow their fare rules.") if free else "No hotel on this trip can be cancelled for free any more. Ask your agent before changing anything."
    elif any(k in q for k in ("today", "next", "plan", "now")):
        n = view["next"]
        answer = f"Next up: {n['title']} ({n['detail']})." if n else "Nothing else is planned on this trip."
    if answer is None:
        now_dt = w.now()
        with w.lock:
            trip = w.trip(trip_id)
            w._message(trip, now_dt, "agent", f"{trip['name']} asks: {question}")  # noqa: SLF001
            w._save(trip)  # noqa: SLF001
        return {"answer": f"I can only answer from your booking, so I've passed this to {trip['agent'].split(',')[0]}, your agent.",
                "source": "agent"}
    return {"answer": answer, "source": "booking record"}
