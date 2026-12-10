"""Trip Watch: Surely's post-booking engine.

A trip is booked through TBO-shaped supplier APIs months before travel. From then on Surely keeps
it alive: it polls the supplier on a risk-based cadence, notices what changed (airline retimes and
cancellations, hotels failing to reconfirm or cancelling, prices dropping while a booking is still
free to cancel, free-cancellation deadlines coming up), and turns each change into an issue with a
ready, proved fix. Customer change requests ("one more night in Rome") go through the same engine.

Nothing is changed at the supplier until the platform rules allow it or a person approves it, and
every change is carried out through the supplier APIs (cancel, then book), with the actual charges
recorded in the trip's ledger.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from surely_models import CityRule, Itinerary, TripSpec

from surely_solver.disruption import Disruption
from surely_solver.engine import Engine
from surely_solver.repair import propose_repair
from surely_solver.watch import policy
from surely_solver.watch.client import SupplierError, TBOClient
from surely_solver.watch.store import Store

RISK_KINDS = {"connection_broken", "flight_cancelled", "supplier_cancelled", "reconfirmation_failed", "schedule_change"}
HARD_TIMING = {"H1", "H2"}  # a retime that breaks these makes the trip impossible
SOFT_TIMING = {"H3", "H4"}  # arriving before check-in opens, an activity now too close: fixable by the agent
CHECK_HOUR = time(9, 0)


def _d(x: str | date) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def _money(n: int) -> str:
    """Indian digit grouping: 1,23,456."""
    s = str(abs(int(n)))
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    out = (head + "," + tail) if head else tail
    return ("-" if n < 0 else "") + "₹" + out


class Watch:
    def __init__(self, engine: Callable[[], Engine], client: TBOClient, store: Store) -> None:
        self._engine = engine
        self.tbo = client
        self.store = store
        self.lock = threading.RLock()

    # ---- config ---------------------------------------------------------------------------
    @property
    def rules(self) -> policy.PlatformRules:
        raw = self.store.get("config", "rules")
        return policy.PlatformRules.model_validate(raw) if raw else policy.PlatformRules()

    def set_rules(self, rules: policy.PlatformRules) -> None:
        self.store.put("config", "rules", rules.model_dump())

    @property
    def engine(self) -> Engine:
        return self._engine()

    def now(self) -> datetime:
        return self.tbo.sim_now()

    def reset(self) -> None:
        with self.lock:
            self.store.clear()
            self.tbo.sim_reset()

    # ---- persistence helpers --------------------------------------------------------------
    def _seq(self, kind: str) -> int:
        n = int(self.store.get("seq", kind, 0)) + 1
        self.store.put("seq", kind, n)
        return n

    def trip(self, trip_id: str) -> dict:
        t = self.store.get("trip", trip_id)
        if t is None:
            raise KeyError(trip_id)
        return t

    def trips(self) -> list[dict]:
        return self.store.all("trip")

    def _save(self, trip: dict) -> None:
        self.store.put("trip", trip["id"], trip)

    def issues(self, trip_id: str | None = None) -> list[dict]:
        out = self.store.all("issue")
        return [i for i in out if trip_id is None or i["trip_id"] == trip_id]

    def issue(self, issue_id: str) -> dict:
        i = self.store.get("issue", issue_id)
        if i is None:
            raise KeyError(issue_id)
        return i

    def _log(self, trip: dict, now: datetime, text: str, kind: str = "event") -> None:
        trip.setdefault("timeline", []).append({"at": now.isoformat(), "kind": kind, "text": text})

    def _message(self, trip: dict, now: datetime, to: str, text: str) -> None:
        trip.setdefault("messages", []).append({"at": now.isoformat(), "to": to, "text": text})

    def _ledger(self, trip: dict, now: datetime, kind: str, amount: int, note: str) -> None:
        trip.setdefault("ledger", []).append({"at": now.isoformat(), "kind": kind, "amount": int(amount), "note": note})

    # =======================================================================================
    # Booking through the supplier APIs
    # =======================================================================================
    def _book_flight(self, leg, pax: int) -> dict:
        results = self.tbo.air_search(leg.origin, leg.dest, leg.dep_local.date(), pax)
        hit = next((r for r in results if r["Segments"][0][0]["FlightId"] == leg.flight_id), None)
        if hit is None:
            raise SupplierError(f"{leg.flight_id} not offered any more")
        q = self.tbo.fare_quote(hit["ResultIndex"], pax)
        if q["Results"]["IsLCC"]:
            t = self.tbo.air_ticket(result_index=hit["ResultIndex"], pax=pax)
        else:
            held = self.tbo.air_book(hit["ResultIndex"], pax)
            t = self.tbo.air_ticket(booking_id=held["BookingId"])
        return {"key": f"F:{leg.flight_id}", "kind": "flight", "ref": leg.flight_id, "booking_id": t["BookingId"],
                "pnr": t["PNR"], "paid": t["TotalFare"], "status": "active", "lcc": q["Results"]["IsLCC"],
                "refundable": q["Results"]["IsRefundable"], "origin": leg.origin, "dest": leg.dest,
                "date": leg.dep_local.date().isoformat(), "dep": leg.dep_local.isoformat(), "arr": leg.arr_local.isoformat(),
                "planned_dep": leg.dep_local.isoformat(), "planned_arr": leg.arr_local.isoformat(),
                "label": f"{leg.origin} → {leg.dest} {leg.dep_local:%d %b %H:%M}"}

    def _book_stay(self, stay, trip_id: str) -> dict:
        room = self.tbo.hotel_search(stay.hotel_id, stay.check_in, stay.check_out, stay.rooms)
        if room is None:
            raise SupplierError(f"{stay.hotel_id} has no rooms for {stay.check_in}")
        pre = self.tbo.hotel_prebook(room["BookingCode"])
        live = pre["HotelResult"][0]["Rooms"][0]
        b = self.tbo.hotel_book(live["BookingCode"], live["TotalFare"], trip_id)
        name = self.engine.cat.hotel[stay.hotel_id].name
        return {"key": f"H:{stay.hotel_id}:{stay.check_in}", "kind": "stay", "ref": stay.hotel_id, "booking_id": b["BookingId"],
                "confirmation": b["ConfirmationNumber"], "paid": b["TotalFare"], "status": "active", "city": stay.city,
                "date": stay.check_in.isoformat(), "check_in": stay.check_in.isoformat(), "check_out": stay.check_out.isoformat(),
                "rooms": stay.rooms, "refundable": live["IsRefundable"], "lcd": live["LastCancellationDeadline"],
                "label": f"{name}, {stay.city}, {(n := (stay.check_out - stay.check_in).days)} night{"s" if n != 1 else ""} from {stay.check_in:%d %b}"}

    def _book_activity(self, a, pax: int) -> dict:
        b = self.tbo.activity_book(a.activity_id, a.day, pax)
        name = self.engine.cat.activity[a.activity_id].name
        return {"key": f"A:{a.activity_id}:{a.day}", "kind": "activity", "ref": a.activity_id, "booking_id": b["BookingId"],
                "paid": b["TotalFare"], "status": "active", "city": a.city, "date": a.day.isoformat(),
                "label": f"{name}, {a.day:%d %b}"}

    def book(self, spec: TripSpec, itn: Itinerary, name: str = "Traveller", agent: str = "Agent") -> dict:
        """Book every item of a proved itinerary through the supplier APIs and start watching it."""
        with self.lock:
            now = self.now()
            first = min(leg.dep_local for leg in itn.flights)
            if now.date() >= first.date():
                raise ValueError(f"the simulated clock ({now:%d %b %Y}) is already at or past departure; restart the Trip Watch demo")
            trip_id = f"T-{self._seq('trip'):04d}"
            pax = itn.travellers
            items = [self._book_flight(leg, pax) for leg in sorted(itn.flights, key=lambda x: x.dep_local)]
            items += [self._book_stay(s, trip_id) for s in itn.stays]
            items += [self._book_activity(a, pax) for a in itn.activities]
            self._mark_connections(items)
            trip = {"id": trip_id, "name": name, "agent": agent, "booked_at": now.isoformat(), "status": "active",
                    "spec": spec.model_dump(mode="json"), "itinerary": itn.model_dump(mode="json"),
                    "items": items, "timeline": [], "messages": [], "ledger": [],
                    "departure": items[0]["date"], "return": max(i["date"] for i in items if i["kind"] == "flight"),
                    "transfers_note": f"{len(itn.transfers)} airport transfers arranged locally (TBO Transfers API not mocked)"}
            for it in items:
                self._schedule(it, now)
                self._ledger(trip, now, "paid", it["paid"], f"booked {it['label']}")
            paid = sum(i["paid"] for i in items)
            self._log(trip, now, f"Booked {len(items)} items through the TBO APIs for {_money(paid)}; Surely is now watching.", "booked")
            self._message(trip, now, "traveller", f"Hi {name}, your trip is confirmed. We'll keep an eye on it until you're home.")
            self._save(trip)
            return trip

    @staticmethod
    def _mark_connections(items: list[dict]) -> None:
        legs = sorted((i for i in items if i["kind"] == "flight" and i["status"] == "active"), key=lambda i: i["dep"])
        for i in legs:
            i["connection"] = False
        for a, b in zip(legs, legs[1:]):
            if a["dest"] == b["origin"] and a["arr"][:10] == b["dep"][:10]:
                a["connection"] = b["connection"] = True

    # =======================================================================================
    # Cadence
    # =======================================================================================
    def _schedule(self, it: dict, now: datetime) -> None:
        self._schedule_status(it, now)
        self._schedule_price(it, now)

    def _schedule_status(self, it: dict, now: datetime) -> None:
        today = now.date()
        if it["kind"] == "activity":
            it["next_status"] = None  # activities are not monitored yet (sightseeing detail not mocked)
            return
        step = policy.status_interval((_d(it["date"]) - today).days, it.get("connection", False))
        nxt = today + timedelta(days=step)
        if it["kind"] == "stay":
            reconf = policy.reconfirmation_check(_d(it["check_in"]))
            if today < reconf <= nxt:
                nxt = reconf  # never skip the day after the hotel reconfirms
        it["next_status"] = min(nxt, _d(it["date"])).isoformat()

    def _schedule_price(self, it: dict, now: datetime) -> None:
        today = now.date()
        if it["kind"] == "stay" and it.get("refundable") and it.get("lcd"):
            p = policy.price_interval((_d(it["lcd"]) - today).days)
            it["next_price"] = None if p is None else min(today + timedelta(days=p), _d(it["lcd"])).isoformat()
        else:
            it["next_price"] = None

    # =======================================================================================
    # Time machine
    # =======================================================================================
    def advance(self, days: int, stop_on_action: bool = False) -> dict:
        """Move the simulated clock forward one day at a time, running every check that falls due.
        With stop_on_action, stop on the first day that produces something an agent must decide."""
        steps: list[dict] = []
        with self.lock:
            start = self.now()
            for i in range(1, days + 1):
                day = datetime.combine(start.date() + timedelta(days=i), CHECK_HOUR)
                self.tbo.sim_set(day)
                new = self.tick(day)
                steps.append({"day": day.date().isoformat(), "issues": [x["id"] for x in new]})
                if stop_on_action and any(x["status"] == "open" and x["needs"] == "agent" for x in new):
                    break  # traveller offers wait in their app; the agent is only stopped for their own decisions
                if not any(t["status"] == "active" for t in self.trips()):
                    break  # everyone is home: nothing left to watch
        return {"now": self.now().isoformat(), "steps": steps,
                "new_issues": [self.issue(x) for s in steps for x in s["issues"]]}

    def _expire_offers(self, trip: dict, now: datetime) -> None:
        """A price drop or upgrade is only free while the current booking can be cancelled for free."""
        items = {i["key"]: i for i in trip["items"]}
        for i in self.issues(trip["id"]):
            if i["status"] != "open" or i["kind"] not in ("price_drop", "upgrade_offer"):
                continue
            it = items.get(i["item"])
            if it is None or it["status"] != "active" or (it.get("lcd") and _d(it["lcd"]) < now.date()):
                i["status"] = "expired"
                self.store.put("issue", i["id"], i)

    def tick(self, now: datetime) -> list[dict]:
        new: list[dict] = []
        for trip in self.trips():
            if trip["status"] != "active":
                continue
            self._expire_offers(trip, now)
            if now.date() > _d(trip["return"]):
                for i in self.issues(trip["id"]):
                    if i["status"] == "open":
                        i["status"] = "expired"
                        self.store.put("issue", i["id"], i)
                trip["status"] = "completed"
                self._log(trip, now, "Traveller is home. Trip closed.", "completed")
                self._message(trip, now, "traveller", f"Welcome home, {trip['name']}! How was the trip? Reply to plan the next one.")
                self._save(trip)
                continue
            for it in list(trip["items"]):
                if it["status"] != "active":
                    continue
                if it.get("next_status") and _d(it["next_status"]) <= now.date():
                    new += self._check_status(trip, it, now)
                    if it["status"] == "active":
                        self._schedule_status(it, now)
                if it["status"] == "active" and it.get("next_price") and _d(it["next_price"]) <= now.date():
                    new += self._check_price(trip, it, now)
                    if it["status"] == "active":
                        self._schedule_price(it, now)
            new += self._deadlines(trip, now)
            self._save(trip)
        return new

    # =======================================================================================
    # Checks
    # =======================================================================================
    def _count(self, what: str) -> None:
        m = self.store.get("meter", "watch", {})
        m[what] = m.get(what, 0) + 1
        self.store.put("meter", "watch", m)

    @staticmethod
    def _listed(issue: dict | None) -> list[dict]:
        return [issue] if issue is not None else []

    def _check_status(self, trip: dict, it: dict, now: datetime) -> list[dict]:
        self._count("status")
        if it["kind"] == "flight":
            return self._check_flight(trip, it, now)
        if it["kind"] == "stay":
            return self._check_hotel(trip, it, now)
        return []

    def _overlay(self, trip: dict) -> Itinerary:
        """The booked itinerary with every retime the airlines have announced applied."""
        itn = Itinerary.model_validate(trip["itinerary"])
        times = {i["ref"]: (i["dep"], i["arr"]) for i in trip["items"] if i["kind"] == "flight" and i["status"] == "active"}
        legs = [leg.model_copy(update={"dep_local": datetime.fromisoformat(times[leg.flight_id][0]),
                                       "arr_local": datetime.fromisoformat(times[leg.flight_id][1])})
                if leg.flight_id in times else leg for leg in itn.flights]
        return itn.model_copy(update={"flights": legs})

    def _check_flight(self, trip: dict, it: dict, now: datetime) -> list[dict]:
        view = self.tbo.air_details(it["booking_id"])
        seg = view["Segments"][0]
        if view["Status"] == "CancelledByAirline" or seg["FlightStatus"] == "Cancelled":
            self._log(trip, now, f"Airline cancelled {it['label']}.", "alert")
            return self._listed(self._repair_issue(trip, now, "flight_cancelled", f"Airline cancelled {it['label']}",
                                       Disruption(kind="flight_cancelled", at=now.date(), flight_ids=[it["ref"]]),
                                       occurred=it, detail="The airline cancelled this flight. Rebooking is free (airline-initiated)."))
        if seg["DepTime"] == it["dep"]:
            return []
        old_dep = datetime.fromisoformat(it["dep"])
        new_dep, new_arr = datetime.fromisoformat(seg["DepTime"]), datetime.fromisoformat(seg["ArrTime"])
        delta = int((new_dep - old_dep).total_seconds() // 60)
        it["dep"], it["arr"] = seg["DepTime"], seg["ArrTime"]
        it["label"] = f"{it['origin']} → {it['dest']} {new_dep:%d %b %H:%M}"
        spec = TripSpec.model_validate(trip["spec"])
        card = self.engine.checker.check(self._overlay(trip), spec)
        failed = {c.id: c.detail for c in card.checks if not c.passed}
        hard = {k: v for k, v in failed.items() if k in HARD_TIMING}
        soft = {k: v for k, v in failed.items() if k in SOFT_TIMING}
        when = f"{abs(delta)} min {'later' if delta > 0 else 'earlier'}"
        self._log(trip, now, f"Airline retimed {it['origin']} → {it['dest']} on {old_dep:%d %b}: now {new_dep:%H:%M}, {when}.", "alert")
        if hard:
            detail = "; ".join(hard.values())
            return self._listed(self._repair_issue(trip, now, "connection_broken",
                                       f"Retime breaks the connection: {it['origin']} → {it['dest']} now {new_dep:%H:%M}",
                                       Disruption(kind="flight_cancelled", at=now.date(), flight_ids=[it["ref"]],
                                                  note="schedule change breaks a connection"),
                                       occurred=it, detail=f"{detail}. The airline changed the time, so rebooking is free."))
        issue = self._new_issue(trip, now, "schedule_change", "info" if not soft else "action",
                                f"Flight retimed {when}: {it['origin']} → {it['dest']} now {new_dep:%H:%M}",
                                detail=("Every connection still works. " if not soft else "Connections still work, but: "
                                        + "; ".join(soft.values()) + ". ") + "Transfers re-timed.",
                                item=it["key"])
        if not soft and self.rules.auto_accept_safe_retimes:
            issue["status"] = "auto_applied"
            issue["decided_by"] = "platform rule: accept retimes that keep every connection valid"
            self._message(trip, now, "traveller",
                          f"Heads up: your {it['origin']} → {it['dest']} flight on {old_dep:%d %b} now leaves at {new_dep:%H:%M} "
                          f"({when}). Everything else still fits; your pickup has been moved.")
        else:
            issue["options"] = ["accept"]
            issue["needs"] = "agent"
        self.store.put("issue", issue["id"], issue)
        return [issue]

    def _check_hotel(self, trip: dict, it: dict, now: datetime) -> list[dict]:
        d = self.tbo.hotel_detail(it["booking_id"])
        if d["BookingStatus"] == "CancelledBySupplier":
            self._log(trip, now, f"{it['label']}: the hotel cancelled the booking (overbooked).", "alert")
            return self._listed(self._repair_issue(trip, now, "supplier_cancelled", f"Hotel cancelled: {it['label']}",
                                       Disruption(kind="hotel_overbooked", at=now.date(), hotel_ids=[it["ref"]]),
                                       occurred=it, detail="The hotel cancelled on its side. Rebooking elsewhere costs no penalty."))
        if d["SupplierReconfirmation"] == "Failed" and not it.get("reconf_failed"):
            it["reconf_failed"] = True
            self._log(trip, now, f"{it['label']}: the hotel did not reconfirm the booking.", "alert")
            return self._listed(self._repair_issue(trip, now, "reconfirmation_failed", f"Hotel did not reconfirm: {it['label']}",
                                       Disruption(kind="hotel_overbooked", at=now.date(), hotel_ids=[it["ref"]]),
                                       occurred=it, detail="Arrival is a week away and the hotel has not reconfirmed. "
                                                           "Surely found a proved replacement before the traveller lands to a surprise."))
        if d["SupplierReconfirmation"] == "Confirmed" and not it.get("reconfirmed"):
            it["reconfirmed"] = True
            self._log(trip, now, f"{it['label']}: reconfirmed by the hotel.", "ok")
        return []

    def _check_price(self, trip: dict, it: dict, now: datetime) -> list[dict]:
        """One city-wide hotel search per check: it re-prices the traveller's own room (a price drop is
        found money) and shows premium rooms on deal in the same city (an upgrade the traveller may want,
        and premium supply TBO would otherwise not sell)."""
        self._count("search")
        results = self.tbo.hotel_search_city(it["city"], _d(it["check_in"]), _d(it["check_out"]), it["rooms"])
        out: list[dict] = []
        mine = next((h for h in results if h["HotelCode"] == it["ref"]), None)
        if mine is not None:
            out += self._price_drop(trip, it, mine["Rooms"][0], now)
        if it["status"] == "active":
            up = self._upgrade_offer(trip, it, results, now)
            if up is not None:
                out.append(up)
        return out

    def _price_drop(self, trip: dict, it: dict, room: dict, now: datetime) -> list[dict]:
        price, paid = room["TotalFare"], it["paid"]
        rules = self.rules
        if not rules.worth_rebooking(paid, price):
            return []
        saving = paid - price
        open_same = [i for i in self.issues(trip["id"]) if i["kind"] == "price_drop" and i["item"] == it["key"] and i["status"] == "open"]
        for o in open_same:  # a better drop replaces the older offer
            if o["money"]["saving"] >= saving:
                return []
            o["status"] = "superseded"
            self.store.put("issue", o["id"], o)
        split = rules.split(saving)
        issue = self._new_issue(
            trip, now, "price_drop", "action", f"Price drop: {it['label']} now {_money(price)} (was {_money(paid)})",
            detail=(f"Same hotel, same room, same dates. The booking is still free to cancel until {_d(it['lcd']):%d %b}, "
                    f"so rebooking saves {_money(saving)} with no risk."),
            item=it["key"], money={"saving": saving, "old": paid, "new": price, "split": split},
            proposal={"type": "rebook_same", "booking_code": room["BookingCode"], "new_total": price})
        self._log(trip, now, f"Price watch: {it['label']} dropped to {_money(price)} ({_money(saving)} below what was paid).", "money")
        if rules.auto_rebook_price_drops:
            self._decide(trip, issue, now, "platform rule: rebook price drops automatically")
            return [issue]
        issue["options"] = ["rebook", "dismiss"]
        issue["needs"] = "agent"
        self.store.put("issue", issue["id"], issue)
        return [issue]

    def _upgrade_offer(self, trip: dict, it: dict, results: list[dict], now: datetime) -> dict | None:
        rules = self.rules
        if not rules.upgrade_offers or not it.get("refundable"):
            return None
        offered = {h["HotelCode"]: h["Rooms"][0]["TotalFare"] for h in results}
        for o in self.issues(trip["id"]):
            if o["kind"] == "upgrade_offer" and o["item"] == it["key"] and o["status"] == "open":
                live = offered.get(o["proposal"]["hotel_id"])
                if live is not None and live <= o["proposal"]["new_total"] * 1.02:
                    return None  # the open offer still stands
                o["status"] = "expired"  # the deal ended before the traveller answered
                self.store.put("issue", o["id"], o)
        cat = self.engine.cat
        mine = cat.hotel[it["ref"]]
        declined = set(it.get("declined_upgrades", []))
        best = None
        for h in results:
            hid = h["HotelCode"]
            ch = cat.hotel.get(hid)
            if hid == it["ref"] or hid in declined or ch is None or ch.stars <= mine.stars:
                continue
            room = h["Rooms"][0]
            total, published = room["TotalFare"], room.get("PublishedFare", room["TotalFare"])
            if total > published * (1 - rules.upgrade_min_discount_pct):
                continue  # not on deal: no reason to interrupt the traveller
            extra = total - it["paid"]
            if extra > it["paid"] * rules.upgrade_max_extra_pct:
                continue
            value = (published - total) - max(extra, 0)
            if best is None or value > best[0]:
                best = (value, ch, room)
        if best is None:
            return None
        _, ch, room = best
        # the upgraded plan must still pass every rule (check-in times, budget raised by what the traveller pays)
        itn = Itinerary.model_validate(trip["itinerary"])
        spec = TripSpec.model_validate(trip["spec"])
        old = next((s for s in itn.stays if s.hotel_id == it["ref"] and s.check_in.isoformat() == it["check_in"]), None)
        if old is None:
            return None
        nights = [old.check_in + timedelta(i) for i in range((old.check_out - old.check_in).days)]
        rates = [ch.rate[n.isoformat()] for n in nights]
        new_stay = old.model_copy(update={"hotel_id": ch.id, "nightly_rates": rates, "total": sum(rates) * old.rooms})
        stays = [new_stay if s is old else s for s in itn.stays]
        cand = itn.model_copy(update={"stays": stays, "total_cost": itn.total_cost - old.total + new_stay.total})
        spec2 = spec.model_copy(update={"budget": max(spec.budget, cand.total_cost)})
        proved = self.engine.prove(cand, spec2)
        if proved.proof is None or not proved.proof.passed:
            return None
        extra = room["TotalFare"] - it["paid"]
        markup = int(max(extra, 0) * rules.agent_markup_pct)
        n = len(nights)
        issue = self._new_issue(
            trip, now, "upgrade_offer", "info",
            f"Upgrade on offer: {ch.name} ({ch.stars}★) for {_money(extra + markup)} more",
            detail=(f"{ch.name} is selling its {n} night{'s' if n != 1 else ''} at {_money(room['TotalFare'])}, "
                    f"{_money(room['PublishedFare'] - room['TotalFare'])} below its published rate. "
                    f"The current booking is still free to cancel, the plan is re-checked, and nothing changes "
                    f"unless the traveller says yes."),
            item=it["key"],
            money={"extra": extra, "markup": markup, "traveller_pays": extra + markup, "published": room["PublishedFare"],
                   "offered": room["TotalFare"], "below_published": room["PublishedFare"] - room["TotalFare"],
                   "stars_from": mine.stars, "stars_to": ch.stars},
            proposal={"type": "upgrade", "hotel_id": ch.id, "booking_code": room["BookingCode"], "new_total": room["TotalFare"],
                      "itinerary": proved.model_dump(mode="json"), "spec": spec2.model_dump(mode="json"),
                      "proof": {"passed": True, "checks": len(proved.proof.checks), "failed": []}})
        issue["options"] = ["upgrade", "dismiss"]
        issue["needs"] = "traveller"
        self.store.put("issue", issue["id"], issue)
        self._log(trip, now, f"Upgrade radar: {ch.name} ({ch.stars}★) on deal in {it['city']}; offered to the traveller.", "money")
        self._message(trip, now, "traveller", f"Fancy an upgrade? {ch.name} ({ch.stars}★) has your dates at "
                                              f"{_money(room['PublishedFare'] - room['TotalFare'])} off. Switch for "
                                              f"{_money(extra + markup)} more; tap to see it.")
        return issue

    def _deadlines(self, trip: dict, now: datetime) -> list[dict]:
        out = []
        for it in trip["items"]:
            if it["status"] != "active" or it["kind"] != "stay" or not it.get("lcd") or it.get("deadline_warned"):
                continue
            left = (_d(it["lcd"]) - now.date()).days
            if 0 <= left <= self.rules.deadline_warning_days:
                it["deadline_warned"] = True
                open_issues = [i for i in self.issues(trip["id"]) if i["status"] == "open"]
                advice = ("Keep it: nothing on this trip is at risk." if not open_issues
                          else "Decide the open issues on this trip first; releasing is still free until then.")
                issue = self._new_issue(trip, now, "deadline", "action",
                                        f"Free cancellation ends {_d(it['lcd']):%d %b}: {it['label']}",
                                        detail=f"After that, cancelling costs money. {advice}",
                                        item=it["key"], money={"at_risk": it["paid"]})
                issue["options"] = ["keep"]
                issue["needs"] = "agent"
                if not open_issues and self.rules.auto_keep_at_deadline:
                    issue["severity"] = "info"
                    issue["status"] = "auto_applied"
                    issue["decided_by"] = "platform rule: keep bookings at their deadline when nothing on the trip is at risk"
                    self._log(trip, now, f"Free cancellation ends {_d(it['lcd']):%d %b} for {it['label']}: kept, nothing at risk.", "decision")
                self.store.put("issue", issue["id"], issue)
                out.append(issue)
        return out

    # =======================================================================================
    # Issues and proposals
    # =======================================================================================
    def _new_issue(self, trip: dict, now: datetime, kind: str, severity: str, title: str, *, detail: str = "",
                   item: str | None = None, money: dict | None = None, proposal: dict | None = None) -> dict:
        return {"id": f"I-{self._seq('issue'):04d}", "trip_id": trip["id"], "kind": kind, "severity": severity,
                "title": title, "detail": detail, "item": item, "money": money or {}, "proposal": proposal,
                "detected_at": now.isoformat(), "status": "open", "options": [], "needs": "agent",
                "days_to_departure": (_d(trip["departure"]) - now.date()).days}

    def _trim(self, old: Itinerary, new: Itinerary, spec: TripSpec) -> Itinerary:
        """A fix should change only what it must: drop activities the repair added that the traveller
        never booked (the planner adds them for utility), then prove the trimmed plan again."""
        before = {(a.activity_id, a.day) for a in old.activities}
        extra = [a for a in new.activities if (a.activity_id, a.day) not in before]
        if not extra:
            return new
        keep = [a for a in new.activities if (a.activity_id, a.day) in before]
        trimmed = new.model_copy(update={"activities": keep,
                                         "total_cost": new.total_cost - sum(a.price_per_pax * new.travellers for a in extra)})
        proved = self.engine.prove(trimmed, spec)
        return proved if proved.proof is not None and proved.proof.passed else new

    def _diff(self, old: Itinerary, new: Itinerary) -> tuple[list[dict], int]:
        """What a fix changes, as the agent would read it: flights by flight, stays by hotel and dates."""
        cat = self.engine.cat
        def fl(leg) -> str:
            return f"{leg.origin} → {leg.dest} {leg.dep_local:%d %b %H:%M}"
        def st(s) -> str:
            return f"{cat.hotel[s.hotel_id].name}, {s.check_in:%d %b}–{s.check_out:%d %b}"
        changes: list[dict] = []
        kept = 0
        of, nf = {x.flight_id: x for x in old.flights}, {x.flight_id: x for x in new.flights}
        gone = sorted((x for k, x in of.items() if k not in nf), key=lambda x: x.dep_local)
        came = sorted((x for k, x in nf.items() if k not in of), key=lambda x: x.dep_local)
        kept += len(of) - len(gone)
        for i in range(max(len(gone), len(came))):
            changes.append({"kind": "flight", "before": fl(gone[i]) if i < len(gone) else None,
                            "after": fl(came[i]) if i < len(came) else None})
        key = lambda s: (s.hotel_id, s.check_in, s.check_out)  # noqa: E731
        os_, ns_ = {key(x): x for x in old.stays}, {key(x): x for x in new.stays}
        gone_s = [x for k, x in os_.items() if k not in ns_]
        came_s = [x for k, x in ns_.items() if k not in os_]
        kept += len(os_) - len(gone_s)
        for g in gone_s:
            match = next((c for c in came_s if c.city == g.city), None)
            if match is not None:
                came_s.remove(match)
            changes.append({"kind": "stay", "before": st(g), "after": st(match) if match else None})
        changes += [{"kind": "stay", "before": None, "after": st(c)} for c in came_s]
        oa = {(a.activity_id, a.day) for a in old.activities}
        na = {(a.activity_id, a.day) for a in new.activities}
        kept += len(oa & na)
        changes += [{"kind": "activity", "before": cat.activity[a].name, "after": None} for a, _ in oa - na]
        changes += [{"kind": "activity", "before": None, "after": cat.activity[a].name} for a, _ in na - oa]
        return changes, kept

    def _proposal_payload(self, trip: dict, out_itn: Itinerary, spec: TripSpec, penalties: int, delta: int, proof) -> dict:
        changed, kept = self._diff(Itinerary.model_validate(trip["itinerary"]), out_itn)
        return {"type": "itinerary", "itinerary": out_itn.model_dump(mode="json"), "spec": spec.model_dump(mode="json"),
                "changed": changed, "kept": kept, "penalties_estimate": penalties, "price_delta": delta,
                "proof": {"passed": bool(proof and proof.passed),
                          "checks": len(proof.checks) if proof else 0,
                          "failed": [c.id for c in proof.checks if not c.passed] if proof else []}}

    def _repair_issue(self, trip: dict, now: datetime, kind: str, title: str, d: Disruption, *, occurred: dict,
                      detail: str) -> dict | None:
        """A proved fix for a supplier-side change. None when this change already has an open issue
        (the supplier keeps reporting it on every check until someone acts)."""
        if any(i["item"] == occurred["key"] and i["kind"] == kind and i["status"] == "open" for i in self.issues(trip["id"])):
            return None
        spec = TripSpec.model_validate(trip["spec"])
        itn = Itinerary.model_validate(trip["itinerary"])
        res = self.engine.repair(spec, itn, d, time_limit=1.0)
        severity = "urgent" if (_d(trip["departure"]) - now.date()).days <= 14 else "action"
        issue = self._new_issue(trip, now, kind, severity, title, detail=detail, item=occurred["key"])
        if res.status == "ok" and res.proposal is not None:
            p = res.proposal
            new = self._trim(itn, p.itinerary, spec)
            delta = new.total_cost - itn.total_cost
            issue["proposal"] = self._proposal_payload(trip, new, spec, p.penalties_paid, delta, new.proof)
            issue["money"] = {"penalties": p.penalties_paid, "delta": delta}
            cancel = next((c for c in res.comparison if c.name == "cancel_refund"), None)
            if cancel is not None:
                issue["money"]["cancel_refund_penalties"] = cancel.penalties
            issue["options"] = ["apply", "dismiss"]
        else:
            issue["detail"] += f" No valid fix found automatically ({res.note or res.status}); an agent should call the traveller."
            issue["options"] = ["dismiss"]
        self.store.put("issue", issue["id"], issue)
        return issue

    # ---- chaos: a person breaks a live trip on purpose ------------------------------------
    CHAOS_KINDS = ("flight_cancelled", "connection_retime", "reconfirmation_failed", "hotel_overbooked")

    def break_trip(self, trip_id: str, kind: str) -> dict:
        """Make the supplier break one booking on this trip right now, then run Surely's check on it at once.

        This is the demo's chaos button: a judge picks the failure, the mock TBO platform records it against a
        real booking, and the same detection, repair, proof and platform rules that run on the schedule handle
        it. Nothing here bypasses the normal path; only the timing is forced."""
        if kind not in self.CHAOS_KINDS:
            raise ValueError(f"unknown failure '{kind}': choose one of {', '.join(self.CHAOS_KINDS)}")
        started = datetime.now()
        with self.lock:
            trip = self.trip(trip_id)
            if trip["status"] != "active":
                raise ValueError("this trip is no longer active: pick a trip that has not finished")
            now = self.now()
            active = [i for i in trip["items"] if i["status"] == "active"]
            flights = sorted((i for i in active if i["kind"] == "flight" and _d(i["date"]) > now.date()), key=lambda i: i["dep"])
            stays = sorted((i for i in active if i["kind"] == "stay" and _d(i["date"]) > now.date()), key=lambda i: i["date"])
            if kind in ("flight_cancelled", "connection_retime"):
                if not flights:
                    raise ValueError("no upcoming flight on this trip to break")
                it, delta = flights[0], 0
                if kind == "connection_retime":
                    pairs = [(a, b) for a, b in zip(flights, flights[1:]) if a.get("connection") and b.get("connection")
                             and a["dest"] == b["origin"] and a["arr"][:10] == b["dep"][:10]]
                    if pairs:
                        a, b = pairs[0]
                        gap = int((datetime.fromisoformat(b["dep"]) - datetime.fromisoformat(a["arr"])).total_seconds() // 60)
                        it, delta = a, max(30, gap - 25)  # land 25 minutes before the next flight leaves
                    else:
                        delta = 150
                self.tbo.sim_inject(product="air", booking_id=it["booking_id"], at=now.isoformat(),
                                    kind="schedule_change" if kind == "connection_retime" else "flight_cancelled", delta_min=delta)
            else:
                if not stays:
                    raise ValueError("no upcoming hotel on this trip to break")
                it = stays[0]
                self.tbo.sim_inject(product="hotel", booking_id=it["booking_id"], at=now.isoformat(),
                                    kind="reconfirmation_failed" if kind == "reconfirmation_failed" else "supplier_cancelled")
            self._log(trip, now, f"Chaos test: a person made the supplier break {it['label']}.", "alert")
            new = self._check_status(trip, it, now)
            if it["status"] == "active":
                self._schedule_status(it, now)
            self._save(trip)
        return {"kind": kind, "item": it["label"], "issues": new,
                "seconds": round((datetime.now() - started).total_seconds(), 2), "simulated": True}

    # ---- customer change requests ---------------------------------------------------------
    def change_request(self, trip_id: str, kind: str, city: str | None = None, days: int = 1) -> dict:
        """Turn a traveller's request into a proved amendment, priced with the real penalties."""
        with self.lock:
            trip = self.trip(trip_id)
            now = self.now()
            spec = TripSpec.model_validate(trip["spec"])
            itn = Itinerary.model_validate(trip["itinerary"])
            nights = {c.code: sum((s.check_out - s.check_in).days for s in itn.stays if s.city == c.code) for c in spec.cities}
            total = sum(nights.values())
            if kind in ("extend_city", "shorten_city"):
                if city not in nights:
                    raise ValueError(f"{city} is not on this trip")
                step = 1 if kind == "extend_city" else -1
                if nights[city] + step < 1:
                    raise ValueError(f"{city} already has a single night; remove the city instead")
                cities = [c.model_copy(update={"min_nights": nights[c.code] + (step if c.code == city else 0),
                                               "max_nights": nights[c.code] + (step if c.code == city else 0)})
                          for c in spec.cities]
                spec2 = spec.model_copy(update={"cities": cities, "total_nights_min": total + step, "total_nights_max": total + step,
                                                "return_latest": spec.return_latest + timedelta(days=step),
                                                "budget": int(spec.budget * 1.25)})
                title = f"Traveller asks: {'one more' if step > 0 else 'one fewer'} night in {self.engine.cat.city[city].name}"
            elif kind == "shift_dates":
                spec2 = spec.model_copy(update={"depart_earliest": spec.depart_earliest + timedelta(days=days),
                                                "return_latest": spec.return_latest + timedelta(days=days),
                                                "cities": [CityRule(code=c.code, must=c.must, min_nights=nights.get(c.code, c.min_nights),
                                                                    max_nights=nights.get(c.code, c.max_nights)) for c in spec.cities],
                                                "budget": int(spec.budget * 1.25)})
                title = f"Traveller asks: move the whole trip {abs(days)} day{'s' if abs(days) != 1 else ''} {'later' if days > 0 else 'earlier'}"
            else:
                raise ValueError(f"unknown change request kind {kind!r}")
            d = Disruption(kind="supplier_failure", at=now.date(), note="customer change request")
            out = propose_repair(spec2, itn, d, self.engine.cat, time_limit=2.0)
            issue = self._new_issue(trip, now, "change_request", "action", title,
                                    detail="Surely re-planned the trip around what is already booked and priced every penalty.")
            if out.proposal is not None:
                p = out.proposal
                proved = self._trim(itn, self.engine.prove(p.itinerary, out.spec), out.spec)
                delta = proved.total_cost - itn.total_cost
                issue["proposal"] = self._proposal_payload(trip, proved, out.spec, p.penalties_paid, delta, proved.proof)
                extra = p.penalties_paid + delta
                issue["money"] = {"penalties": p.penalties_paid, "delta": delta, "extra_for_traveller": extra}
                issue["options"] = ["apply", "dismiss"]
                issue["needs"] = "traveller" if extra <= self.rules.self_serve_change_max_inr else "agent"
                if not issue["proposal"]["proof"]["passed"]:
                    issue["options"] = ["dismiss"]
                    issue["detail"] += " The amended plan failed the checker, so it is not offered."
            else:
                issue["detail"] = "No valid amendment exists that keeps the rest of the trip intact."
                issue["options"] = ["dismiss"]
            self._log(trip, now, title + ".", "request")
            self._save(trip)
            self.store.put("issue", issue["id"], issue)
            return issue

    # =======================================================================================
    # Decisions
    # =======================================================================================
    def dismiss(self, issue_id: str) -> dict:
        with self.lock:
            issue = self.issue(issue_id)
            if issue["status"] != "open":
                raise ValueError(f"issue {issue_id} is {issue['status']}")
            issue["status"] = "dismissed"
            self.store.put("issue", issue_id, issue)
            if issue["kind"] == "upgrade_offer":  # never offer the same hotel again for this stay
                trip = self.trip(issue["trip_id"])
                it = next((i for i in trip["items"] if i["key"] == issue["item"]), None)
                if it is not None:
                    it.setdefault("declined_upgrades", []).append(issue["proposal"]["hotel_id"])
                    self._save(trip)
            return issue

    def approve(self, issue_id: str, decided_by: str = "agent") -> dict:
        with self.lock:
            issue = self.issue(issue_id)
            if issue["status"] != "open":
                raise ValueError(f"issue {issue_id} is {issue['status']}")
            trip = self.trip(issue["trip_id"])
            try:
                self._decide(trip, issue, self.now(), decided_by)
            except ValueError:
                if issue["kind"] in ("price_drop", "upgrade_offer"):  # the deal ended before anyone answered
                    issue["status"] = "expired"
                    self.store.put("issue", issue_id, issue)
                    raise ValueError("That offer has ended at the supplier, so nothing was changed.") from None
                raise
            self._save(trip)
            return issue

    def _decide(self, trip: dict, issue: dict, now: datetime, decided_by: str) -> None:
        """Carry out an issue's fix on the given (in-memory) trip; the caller saves the trip."""
        kind = issue["kind"]
        if kind == "price_drop":
            self._apply_price_drop(trip, issue, now)
        elif kind == "upgrade_offer":
            self._apply_upgrade(trip, issue, now)
        elif kind in ("deadline", "schedule_change"):
            self._log(trip, now, f"{decided_by.capitalize()} acknowledged: {issue['title']}.", "decision")
        elif issue.get("proposal", {}) and issue["proposal"].get("type") == "itinerary":
            self._apply_itinerary(trip, issue, now)
        else:
            raise ValueError("nothing to apply")
        issue["status"] = "approved" if decided_by in ("agent", "traveller") else "auto_applied"
        issue["decided_by"] = decided_by
        issue["decided_at"] = now.isoformat()
        self.store.put("issue", issue["id"], issue)

    def _item(self, trip: dict, key: str) -> dict:
        return next(i for i in trip["items"] if i["key"] == key)

    def _apply_price_drop(self, trip: dict, issue: dict, now: datetime) -> None:
        it = self._item(trip, issue["item"])
        pre = self.tbo.hotel_prebook(issue["proposal"]["booking_code"])
        live = pre["HotelResult"][0]["Rooms"][0]
        if live["TotalFare"] >= it["paid"]:
            raise ValueError("the lower price is gone; nothing was changed")
        new = self.tbo.hotel_book(live["BookingCode"], live["TotalFare"], trip["id"])  # book first: never leave the traveller without a room
        cancel = self.tbo.hotel_cancel(it["booking_id"])
        charge = int(cancel["CancellationCharge"])
        old_paid, old_conf = it["paid"], it["confirmation"]
        saving = old_paid - live["TotalFare"] - charge
        it.update({"booking_id": new["BookingId"], "confirmation": new["ConfirmationNumber"], "paid": live["TotalFare"]})
        self._ledger(trip, now, "refund", old_paid - charge, f"cancelled {old_conf}" + (f" ({_money(charge)} charged)" if charge else " (free)"))
        self._ledger(trip, now, "paid", live["TotalFare"], f"rebooked same room as {new['ConfirmationNumber']}")
        self._ledger(trip, now, "saving", saving, "price drop captured")
        split = self.rules.split(saving)
        issue["money"]["split"] = split
        issue["money"]["captured"] = saving
        self._log(trip, now, f"Rebooked {it['label']} at {_money(live['TotalFare'])}: saved {_money(saving)}.", "money")
        self._message(trip, now, "traveller", f"Good news: your hotel got cheaper, so we rebooked the same room. "
                                              f"{_money(split['traveller'])} is back in your wallet. New confirmation {new['ConfirmationNumber']}.")

    def _apply_upgrade(self, trip: dict, issue: dict, now: datetime) -> None:
        it = self._item(trip, issue["item"])
        pre = self.tbo.hotel_prebook(issue["proposal"]["booking_code"])
        live = pre["HotelResult"][0]["Rooms"][0]
        if live["TotalFare"] > issue["proposal"]["new_total"] * 1.02:
            raise ValueError("the upgrade price is gone; nothing was changed")
        new = self.tbo.hotel_book(live["BookingCode"], live["TotalFare"], trip["id"])  # book first, then release the old room
        charge = int(self.tbo.hotel_cancel(it["booking_id"])["CancellationCharge"])
        old_paid, old_label = it["paid"], it["label"]
        ch = self.engine.cat.hotel[issue["proposal"]["hotel_id"]]
        nights = (_d(it["check_out"]) - _d(it["check_in"])).days
        it.update({"ref": ch.id, "key": f"H:{ch.id}:{it['check_in']}", "booking_id": new["BookingId"],
                   "confirmation": new["ConfirmationNumber"], "paid": live["TotalFare"],
                   "refundable": live["IsRefundable"], "lcd": live["LastCancellationDeadline"], "deadline_warned": False,
                   "label": f"{ch.name}, {it['city']}, {nights} night{'s' if nights != 1 else ''} from {_d(it['check_in']):%d %b}"})
        issue["item"] = it["key"]
        trip["itinerary"] = issue["proposal"]["itinerary"]
        trip["spec"] = issue["proposal"]["spec"]
        markup = issue["money"]["markup"]
        self._ledger(trip, now, "refund", old_paid - charge, f"released {old_label}")
        self._ledger(trip, now, "paid", live["TotalFare"], f"upgraded to {ch.name} ({new['ConfirmationNumber']})")
        self._ledger(trip, now, "upsell", live["TotalFare"] - old_paid, f"premium room sold: {ch.name}")
        self._ledger(trip, now, "agent_markup", markup, "agent markup on the upgrade")
        self._schedule(it, now)
        self._log(trip, now, f"Upgraded to {ch.name} ({ch.stars}★): traveller paid {_money(issue['money']['traveller_pays'])} more.", "money")
        self._message(trip, now, "traveller", f"Done: you're now staying at {ch.name}. New confirmation {new['ConfirmationNumber']}.")

    def _apply_itinerary(self, trip: dict, issue: dict, now: datetime) -> None:
        new_itn = Itinerary.model_validate(issue["proposal"]["itinerary"])
        new_spec = TripSpec.model_validate(issue["proposal"]["spec"])
        pax = new_itn.travellers
        active = [i for i in trip["items"] if i["status"] == "active"]
        want_f = {leg.flight_id: leg for leg in new_itn.flights}
        want_s = {f"H:{s.hotel_id}:{s.check_in}": s for s in new_itn.stays}
        want_a = {f"A:{a.activity_id}:{a.day}": a for a in new_itn.activities}
        have = {i["key"]: i for i in active}
        # keep a stay whose hotel and dates are unchanged; anything else is cancelled and rebooked
        keep_keys = set()
        for i in active:
            if i["kind"] == "flight" and i["ref"] in want_f:
                keep_keys.add(i["key"])
            elif i["kind"] == "stay" and i["key"] in want_s and want_s[i["key"]].check_out.isoformat() == i["check_out"]:
                keep_keys.add(i["key"])
            elif i["kind"] == "activity" and i["key"] in want_a:
                keep_keys.add(i["key"])
        booked: list[dict] = []
        # book the new pieces first, so a failure leaves the original trip untouched
        try:
            for fid, leg in want_f.items():
                if f"F:{fid}" not in keep_keys:
                    booked.append(self._book_flight(leg, pax))
            for key, s in want_s.items():
                if key not in keep_keys:
                    booked.append(self._book_stay(s, trip["id"]))
            for key, a in want_a.items():
                if key not in keep_keys:
                    booked.append(self._book_activity(a, pax))
        except SupplierError:
            for b in booked:  # compensate: release what was just booked
                self._cancel_item(b)
            raise
        penalties = 0
        for i in active:
            if i["key"] in keep_keys:
                continue
            charge = self._cancel_item(i)
            penalties += charge
            self._ledger(trip, now, "penalty" if charge else "refund", charge if charge else i["paid"],
                         f"cancelled {i['label']}" + (f" ({_money(charge)} charged)" if charge else " (free)"))
        for b in booked:
            self._schedule(b, now)
            self._ledger(trip, now, "paid", b["paid"], f"booked {b['label']}")
        items = trip["items"] + booked
        trip["items"] = [i for i in items if i["status"] == "active"] + [i for i in items if i["status"] != "active"]
        self._mark_connections(trip["items"])
        trip["itinerary"] = new_itn.model_dump(mode="json")
        trip["spec"] = new_spec.model_dump(mode="json")
        legs = [i for i in trip["items"] if i["kind"] == "flight" and i["status"] == "active"]
        trip["departure"] = min(i["date"] for i in legs)
        trip["return"] = max(i["date"] for i in legs)
        issue["money"]["penalties_actual"] = penalties
        changed = len(booked)
        self._log(trip, now, f"Applied: {issue['title']}. {changed} item(s) rebooked, {len(keep_keys)} kept, "
                             f"{_money(penalties)} in actual penalties.", "fixed")
        why = {"connection_broken": "the airline changed a flight time and your connection no longer worked",
               "flight_cancelled": "the airline cancelled one of your flights",
               "supplier_cancelled": "a hotel cancelled your booking on its side",
               "reconfirmation_failed": "a hotel could not reconfirm your room",
               "change_request": "you asked for a change"}.get(issue["kind"], "something changed")
        extra = issue["money"].get("delta", 0) + penalties
        if extra <= 0:
            cost = "at no extra cost to you"
        elif issue["kind"] == "change_request":
            cost = f"for {_money(extra)} extra, as agreed"
        else:
            cost = f"(fare difference {_money(extra)}, no penalties)"
        self._message(trip, now, "traveller", f"Update on your trip: {why}. We've sorted it {cost}: {changed} booking(s) "
                                              f"changed, everything else stays as it was. Your updated plan is in the app.")

    def _cancel_item(self, it: dict) -> int:
        if it["kind"] == "flight":
            res = self.tbo.air_cancel(it["booking_id"], "Surely: itinerary amendment")
            charge = int(res["CancellationCharge"])
        elif it["kind"] == "stay":
            charge = int(self.tbo.hotel_cancel(it["booking_id"])["CancellationCharge"])
        else:
            charge = int(self.tbo.activity_cancel(it["booking_id"])["CancellationCharge"])
        it["status"] = "cancelled"
        return charge

    # =======================================================================================
    # Views
    # =======================================================================================
    def summary(self) -> dict[str, Any]:
        trips, issues = self.trips(), self.issues()
        ledger = [e for t in trips for e in t.get("ledger", [])]
        return {
            "now": self.now().isoformat(),
            "trips": len(trips), "active": sum(t["status"] == "active" for t in trips),
            "open_issues": sum(i["status"] == "open" for i in issues),
            "auto_handled": sum(i["status"] == "auto_applied" for i in issues),
            "resolved": sum(i["status"] in ("approved", "auto_applied") for i in issues),
            "savings_captured": sum(e["amount"] for e in ledger if e["kind"] == "saving"),
            "penalties_paid": sum(e["amount"] for e in ledger if e["kind"] == "penalty"),
            "penalties_avoided": sum(i["money"].get("cancel_refund_penalties", 0) - i["money"].get("penalties_actual", i["money"].get("penalties", 0))
                                     for i in issues if i["status"] in ("approved", "auto_applied") and "cancel_refund_penalties" in i["money"]),
            "upsell_value": sum(e["amount"] for e in ledger if e["kind"] == "upsell"),
            "agent_markup": sum(e["amount"] for e in ledger if e["kind"] == "agent_markup"),
            "booked_value": sum(i["paid"] for t in trips for i in t["items"] if i["status"] == "active"),
            "by_kind": {k: sum(i["kind"] == k for i in issues) for k in sorted({i["kind"] for i in issues})},
        }

    def risk(self, trip: dict, issues: list[dict] | None = None) -> dict[str, Any]:
        """How fragile a booked trip is right now, 0 (calm) to 100, with the reasons an agent would want."""
        now = self.now().date()
        issues = self.issues(trip["id"]) if issues is None else issues
        if trip["status"] != "active":
            return {"score": 0, "level": "done", "reasons": ["trip completed"]}
        active = [i for i in trip["items"] if i["status"] == "active"]
        score, reasons = 0, []
        open_i = [i for i in issues if i["status"] == "open"]
        urgent = sum(i["severity"] == "urgent" and i["kind"] in RISK_KINDS for i in open_i)
        if urgent:
            score += 30 * urgent
            reasons.append(f"{urgent} urgent decision{'s' if urgent > 1 else ''}")
        acts = sum(i["severity"] == "action" and i["kind"] in RISK_KINDS for i in open_i)
        if acts:
            score += 15 * acts
            reasons.append(f"{acts} open fix{'es' if acts > 1 else ''}")
        cnx = sum(1 for i in active if i["kind"] == "flight" and i.get("connection")) // 2
        if cnx:
            score += 8 * cnx
            reasons.append(f"{cnx} same-day connection{'s' if cnx > 1 else ''}")
        paid = sum(i["paid"] for i in active) or 1
        locked = sum(i["paid"] for i in active if not i.get("refundable", False))
        if locked / paid > 0.5:
            score += 12
            reasons.append(f"{round(100 * locked / paid)}% of the value is non-refundable")
        days = (_d(trip["departure"]) - now).days
        if 0 <= days <= 14:
            score += 10
            reasons.append(f"departs in {days} days")
        waiting = [i for i in active if i["kind"] == "stay" and 0 <= (_d(i["check_in"]) - now).days <= 6 and not i.get("reconfirmed")]
        if waiting:
            score += 10
            reasons.append("hotel reconfirmation pending")
        score = min(100, score)
        return {"score": score, "level": "high" if score >= 40 else "medium" if score >= 15 else "low",
                "reasons": reasons or ["nothing at risk"]}

    def meter(self) -> dict[str, Any]:
        """Monitoring calls Surely made versus checking every item every day, with illustrative unit costs."""
        status_cost, search_cost = 0.25, 1.00  # same illustrative rupees per call as the mock platform
        smart = self.store.get("meter", "watch", {})
        naive = self.naive_calls()
        s_calls = smart.get("status", 0) + smart.get("search", 0)
        n_calls = naive["status_calls"] + naive["search_calls"]
        s_cost = smart.get("status", 0) * status_cost + smart.get("search", 0) * search_cost
        n_cost = naive["status_calls"] * status_cost + naive["search_calls"] * search_cost
        return {"surely": {"status_calls": smart.get("status", 0), "search_calls": smart.get("search", 0),
                           "calls": s_calls, "cost_inr": round(s_cost, 2)},
                "check_daily": {**naive, "calls": n_calls, "cost_inr": round(n_cost, 2)},
                "saved_pct": round(100 * (1 - s_calls / n_calls), 1) if n_calls else 0.0,
                "unit_cost_inr": {"status": status_cost, "search": search_cost},
                "note": "Illustrative per-call costs; real TBO API pricing is contractual and not public."}

    def naive_calls(self) -> dict[str, Any]:
        """What checking every item every day would have cost so far, for the same trips."""
        now = self.now().date()
        status = search = 0
        for t in self.trips():
            booked = _d(t["booked_at"])
            for it in t["items"]:
                if it["kind"] == "activity":
                    continue
                end = min(now, _d(it["date"]))
                status += max(0, (end - booked).days)
                if it["kind"] == "stay" and it.get("refundable") and it.get("lcd"):
                    search += max(0, (min(now, _d(it["lcd"])) - booked).days)
        return {"status_calls": status, "search_calls": search}
