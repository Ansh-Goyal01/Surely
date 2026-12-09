"""The scripted demo: one family's Europe trip, booked six months out, and what happens next.

The events are scripted on the mock TBO platform against whatever the planner booked, so the story
is the same on every run even if the solver picks slightly different flights:

  Jan   the Paris hotel runs a promotion        -> price drop while still free to cancel
  Feb   the airline retimes the flight home     -> safe, handled automatically, traveller told
  Apr   the first leg is retimed into the hub   -> the connection breaks, Surely proposes a proved fix
  Jun   the first hotel fails to reconfirm      -> a week before arrival, Surely finds a replacement
Customer change requests and free-cancellation deadlines come up along the way.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sutra_models import Itinerary

from sutra_solver.samples import make_spec
from sutra_solver.watch.engine import Watch

BOOKED_ON = datetime(2026, 12, 15, 9, 0)
DEPART = date(2027, 6, 11)


def _connection_first_leg(itn: Itinerary):
    legs = sorted(itn.flights, key=lambda x: x.dep_local)
    for a, b in zip(legs, legs[1:]):
        if a.dest == b.origin and a.arr_local.date() == b.dep_local.date():
            return a, b
    return None, None


def setup_demo(w: Watch) -> dict:
    w.reset()
    w.tbo.sim_config(seeded_life=False)
    w.tbo.sim_set(BOOKED_ON)
    spec = make_spec(("FLR", "BCN", "PAR"), nights=9, budget=700_000, depart=DEPART,
                     interests=("museums", "food"), min_stars=4)
    plan = w.engine.plan(spec, time_limit=1.5)
    if not plan.itineraries:
        raise RuntimeError("demo plan failed")
    itn = plan.itineraries[0]
    trip = w.book(spec, itn, name="Mehra family", agent="Riya, Wanderlust Travels")
    story: list[dict] = []

    # 1. price drop on a refundable hotel whose free cancellation lasts well beyond January
    cat = w.engine.cat
    refundable = [s for s in itn.stays if not cat.hotel[s.hotel_id].non_refundable]
    if refundable:
        s = max(refundable, key=lambda x: x.check_in)
        w.tbo.sim_promo(hotel_id=s.hotel_id, start="2027-01-08", end="2027-02-05", factor=0.78)
        story.append({"at": "2027-01-08", "text": f"{cat.hotel[s.hotel_id].name} pushes unsold rooms at 22% off"})

    # 1b. a premium hotel in the last city pushes unsold rooms in March: an upgrade the family may want
    last = max(itn.stays, key=lambda x: x.check_in)
    booked_stars = cat.hotel[last.hotel_id].stars
    nights = [(last.check_in + timedelta(i)).isoformat() for i in range((last.check_out - last.check_in).days)]
    best = None
    for h in cat.hotels_by_city[last.city]:
        if h.stars <= booked_stars or h.non_refundable or any(h.rooms.get(n, 0) < last.rooms for n in nights):
            continue
        rack = sum(h.rate[n] for n in nights) * last.rooms * 0.98
        factor = last.total * 0.90 / rack  # lands a little above what the family pays after the January price drops
        if 0.45 <= factor <= 0.80 and (best is None or h.stars > best[0].stars):
            best = (h, factor)
    if best is not None:
        h, factor = best
        w.tbo.sim_promo(hotel_id=h.id, start="2027-03-01", end="2027-04-20", factor=round(factor, 3))
        story.append({"at": "2027-03-01", "text": f"{h.name} ({h.stars}★) pushes unsold rooms at {round(100 * (1 - factor))}% off"})

    # 2. a harmless retime on the flight home
    legs = sorted(itn.flights, key=lambda x: x.dep_local)
    home = legs[-1]
    w.tbo.sim_script(code=home.flight_id, kind="schedule_change", at="2027-02-20T08:00:00", delta_min=55)
    story.append({"at": "2027-02-20", "text": f"Airline moves {home.origin} → {home.dest} 55 minutes later"})

    # 3. a retime that breaks the connection at the hub
    first, second = _connection_first_leg(itn)
    if first is not None:
        city = cat.city[first.dest]
        gap = int((second.dep_local - first.arr_local).total_seconds() // 60)
        delta = gap - city.mct_minutes + 25  # lands 25 minutes inside the minimum connection time
        w.tbo.sim_script(code=first.flight_id, kind="schedule_change", at="2027-04-02T08:00:00", delta_min=delta)
        story.append({"at": "2027-04-02", "text": f"Airline moves {first.origin} → {first.dest} {delta} minutes later: "
                                                  f"the {city.name} connection no longer works"})

    # 4. the first hotel fails to reconfirm a week before arrival
    first_stay = min(itn.stays, key=lambda x: x.check_in)
    w.tbo.sim_script(code=first_stay.hotel_id, check_in=first_stay.check_in.isoformat(), kind="reconfirmation_failed",
                     at=(datetime.combine(first_stay.check_in, datetime.min.time()) - timedelta(days=7, hours=-10)).isoformat())
    story.append({"at": (first_stay.check_in - timedelta(days=7)).isoformat(),
                  "text": f"{cat.hotel[first_stay.hotel_id].name} fails to reconfirm"})

    story.sort(key=lambda e: e["at"])
    w.store.put("demo", "story", story)
    return {"trip": trip, "story": story}
