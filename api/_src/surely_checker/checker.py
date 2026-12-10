"""Independent H1-H12 checker, written from the constraint table in SURELY_PROMPT.md.

It imports only the shared types (surely_models) and recomputes everything from the inventory
with plain datetime/zoneinfo arithmetic. It shares NO constraint code with surely_solver
(decision D-005), so "0 invalid plans" is evidence rather than a self-check.

Interpretations (also in docs/ASSUMPTIONS.md):
- Early check-in is not offered by the synthetic inventory, so arrival + transfer must not
  be earlier than the hotel's check-in time (H3).
- Vehicles for transfers = ceil(travellers / 4).
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from surely_models import FlightLeg, Inventory, Itinerary, ProofCard, ProofCheck, TripSpec

VEHICLE_SIZE = 4
DEPARTURE_BUFFER_MIN = 120  # activities must end this long before leaving for the airport

Result = tuple[bool, str, dict[str, Any]]


class Checker:
    def __init__(self, inv: Inventory) -> None:
        self.city = {c.code: c for c in inv.cities}
        self.flight = {f.id: f for f in inv.flights}
        self.hotel = {h.id: h for h in inv.hotels}
        self.activity = {a.id: a for a in inv.activities}
        self.transfer = {t.city: t for t in inv.transfers}

    # ---- helpers -------------------------------------------------------------------------
    def _utc(self, local: datetime, code: str) -> datetime:
        return local.replace(tzinfo=ZoneInfo(self.city[code].tz)).astimezone(timezone.utc)

    def _legs(self, itn: Itinerary) -> list[FlightLeg]:
        return sorted(itn.flights, key=lambda leg: self._utc(leg.dep_local, leg.origin))

    @staticmethod
    def _nights(check_in: date, check_out: date) -> list[date]:
        return [check_in + timedelta(i) for i in range((check_out - check_in).days)]

    @staticmethod
    def _vehicles(travellers: int) -> int:
        return math.ceil(travellers / VEHICLE_SIZE)

    def _recomputed_total(self, itn: Itinerary, spec: TripSpec) -> int:
        trav = spec.travellers
        total = sum(self.flight[leg.flight_id].price * trav for leg in itn.flights)
        for stay in itn.stays:
            hotel = self.hotel[stay.hotel_id]
            total += sum(hotel.rate[d.isoformat()] for d in self._nights(stay.check_in, stay.check_out)) * stay.rooms
        total += sum(self.transfer[t.city].price * self._vehicles(trav) for t in itn.transfers)
        total += sum(self.activity[a.activity_id].price * trav for a in itn.activities)
        return total

    # ---- entry point ---------------------------------------------------------------------
    def check(self, itn: Itinerary, spec: TripSpec) -> ProofCard:
        table = [
            ("H1", "Continuity: in the city of every night's hotel", self._h1),
            ("H2", "Connections respect the airport MCT", self._h2),
            ("H3", "Check-in after arrival + transfer and hotel check-in time", self._h3),
            ("H4", "Activities on open days/hours, inside the stay, no overlaps", self._h4),
            ("H5", "Total cost within budget", self._h5),
            ("H6", "Room occupancy fits the travellers", self._h6),
            ("H7", "Seats and rooms available at quote time", self._h7),
            ("H8", "Return to origin by the end of the window", self._h8),
            ("H9", "Nights per city within bounds", self._h9),
            ("H10", "All must-visit cities included", self._h10),
            ("H11", "Date/time arithmetic across time zones", self._h11),
            ("H12", "Prices equal inventory prices", self._h12),
            ("X1", "Hotel stars meet the minimum", self._x1),
            ("X2", "Required activities are scheduled", self._x2),
        ]
        checks: list[ProofCheck] = []
        for cid, name, fn in table:
            try:
                ok, detail, values = fn(itn, spec)
            except (KeyError, ValueError, IndexError, TypeError, AttributeError) as exc:
                ok, detail, values = False, f"malformed itinerary: {exc!r}", {}
            checks.append(ProofCheck(id=cid, name=name, passed=ok, detail=detail, values=values))
        return ProofCard(checks=checks)

    # ---- H1 ------------------------------------------------------------------------------
    def _h1(self, itn: Itinerary, spec: TripSpec) -> Result:
        legs = self._legs(itn)
        if not legs:
            return False, "no flights", {}
        here = spec.origin
        for leg in legs:
            f = self.flight[leg.flight_id]
            if (f.origin, f.dest) != (leg.origin, leg.dest) or leg.origin != here:
                return False, f"{leg.flight_id} leaves {leg.origin} but the traveller is in {here}", {}
            here = leg.dest
        if here != spec.origin:
            return False, f"trip ends in {here}, not {spec.origin}", {}
        first, last = legs[0].dep_local.date(), legs[-1].dep_local.date()
        nights = [first + timedelta(i) for i in range((last - first).days)]
        for n in nights:
            where = [leg for leg in legs if leg.dep_local.date() <= n][-1].dest
            covering = [s for s in itn.stays if s.check_in <= n < s.check_out]
            if where == spec.origin:
                if covering:
                    return False, f"hotel booked on {n} while at home", {}
            elif len(covering) != 1 or covering[0].city != where or self.hotel[covering[0].hotel_id].city != where:
                return False, f"night of {n}: in {where} but no matching hotel stay", {}
        for s in itn.stays:
            for n in self._nights(s.check_in, s.check_out):
                if n not in nights:
                    return False, f"stay in {s.city} covers {n}, outside the trip", {}
        return True, f"{len(nights)} nights each in the city of a booked hotel", {"nights": len(nights)}

    # ---- H2 ------------------------------------------------------------------------------
    def _h2(self, itn: Itinerary, spec: TripSpec) -> Result:
        legs, connections = self._legs(itn), []
        for a, b in zip(legs, legs[1:]):
            gap = (self._utc(b.dep_local, b.origin) - self._utc(a.arr_local, a.dest)).total_seconds() / 60
            if gap < 0:
                return False, f"{b.flight_id} departs before {a.flight_id} lands", {}
            if a.dep_local.date() == b.dep_local.date() and a.dest == b.origin:
                mct = self.city[a.dest].mct_minutes
                connections.append({"airport": a.dest, "gap_min": int(gap), "mct_min": mct})
                if gap < mct:
                    return False, f"{int(gap)} min at {a.dest}, MCT is {mct}", {"connections": connections}
        return True, f"{len(connections)} connection(s) meet MCT", {"connections": connections}

    # ---- H3 ------------------------------------------------------------------------------
    def _h3(self, itn: Itinerary, spec: TripSpec) -> Result:
        legs, rows = self._legs(itn), []
        for stay in itn.stays:
            arrivals = [leg for leg in legs if leg.dest == stay.city and leg.arr_local.date() == stay.check_in]
            if not arrivals:
                return False, f"no arrival flight into {stay.city} on {stay.check_in}", {}
            arrival = max(arrivals, key=lambda leg: self._utc(leg.arr_local, leg.dest))
            if not any(t.city == stay.city and t.kind == "arrival" for t in itn.transfers):
                return False, f"no arrival transfer into {stay.city}", {}
            ready = arrival.arr_local + timedelta(minutes=self.transfer[stay.city].duration_min)
            opens = datetime.combine(stay.check_in, self.hotel[stay.hotel_id].checkin_time)
            rows.append({"city": stay.city, "ready": ready.isoformat(), "hotel_checkin": opens.isoformat()})
            if ready < opens:
                return False, f"{stay.city}: guest ready {ready:%H:%M}, check-in opens {opens:%H:%M}", {"stays": rows}
            if not any(t.city == stay.city and t.kind == "departure" for t in itn.transfers):
                return False, f"no departure transfer from {stay.city}", {}
        return True, "every arrival clears transfer and check-in time", {"stays": rows}

    # ---- H4 ------------------------------------------------------------------------------
    def _h4(self, itn: Itinerary, spec: TripSpec) -> Result:
        legs = self._legs(itn)
        for a in itn.activities:
            inv_a = self.activity[a.activity_id]
            if inv_a.city != a.city or a.day.weekday() not in inv_a.open_weekdays:
                return False, f"{a.activity_id} is closed on {a.day} ({a.day:%A})", {}
            if a.start_local.date() != a.day or a.end_local.date() != a.day:
                return False, f"{a.activity_id} does not fit inside {a.day}", {}
            if a.start_local.time() < inv_a.open_from or a.end_local.time() > inv_a.open_to:
                return False, f"{a.activity_id} outside opening hours", {}
            stays = [s for s in itn.stays if s.city == a.city and s.check_in <= a.day <= s.check_out]
            if not stays:
                return False, f"{a.activity_id} on {a.day} is outside any stay in {a.city}", {}
            stay, transfer = stays[0], self.transfer[a.city].duration_min
            if a.day == stay.check_in:
                arrival = [leg for leg in legs if leg.dest == a.city and leg.arr_local.date() == a.day][-1]
                if a.start_local < arrival.arr_local + timedelta(minutes=transfer):
                    return False, f"{a.activity_id} starts before the traveller reaches the hotel", {}
            if a.day == stay.check_out:
                leaving = [leg for leg in legs if leg.origin == a.city and leg.dep_local.date() == a.day][0]
                if a.end_local > leaving.dep_local - timedelta(minutes=transfer + DEPARTURE_BUFFER_MIN):
                    return False, f"{a.activity_id} ends too close to the departing flight", {}
        ordered = sorted(itn.activities, key=lambda x: x.start_local)
        for a, b in zip(ordered, ordered[1:]):
            if b.start_local < a.end_local:
                return False, f"{a.activity_id} overlaps {b.activity_id}", {}
        return True, f"{len(ordered)} activities open, inside stays, no overlaps", {"activities": len(ordered)}

    # ---- H5 ------------------------------------------------------------------------------
    def _h5(self, itn: Itinerary, spec: TripSpec) -> Result:
        total = self._recomputed_total(itn, spec)
        return total <= spec.budget, f"recomputed total {total} vs budget {spec.budget}", {
            "recomputed_total": total, "budget": spec.budget}

    # ---- H6 ------------------------------------------------------------------------------
    def _h6(self, itn: Itinerary, spec: TripSpec) -> Result:
        if itn.travellers != spec.travellers:
            return False, f"itinerary is for {itn.travellers}, request has {spec.travellers}", {}
        for s in itn.stays:
            cap = s.rooms * self.hotel[s.hotel_id].max_occupancy
            if cap < spec.travellers:
                return False, f"{s.hotel_id}: {s.rooms} room(s) sleep {cap}, need {spec.travellers}", {}
        return True, f"rooms sleep at least {spec.travellers}", {"travellers": spec.travellers}

    # ---- H7 ------------------------------------------------------------------------------
    def _h7(self, itn: Itinerary, spec: TripSpec) -> Result:
        for leg in itn.flights:
            if self.flight[leg.flight_id].seats_left < spec.travellers:
                return False, f"{leg.flight_id}: {self.flight[leg.flight_id].seats_left} seats left", {}
        for s in itn.stays:
            hotel = self.hotel[s.hotel_id]
            for n in self._nights(s.check_in, s.check_out):
                if hotel.rooms.get(n.isoformat(), 0) < s.rooms:
                    return False, f"{s.hotel_id} has no {s.rooms} room(s) on {n}", {}
        return True, "seats and rooms available", {}

    # ---- H8 ------------------------------------------------------------------------------
    def _h8(self, itn: Itinerary, spec: TripSpec) -> Result:
        legs = self._legs(itn)
        if not legs or legs[0].origin != spec.origin or legs[-1].dest != spec.origin:
            return False, "trip does not start and end at the origin", {}
        out, back = legs[0].dep_local.date(), legs[-1].arr_local.date()
        ok = spec.depart_earliest <= out and back <= spec.return_latest
        return ok, f"departs {out}, home {back}, window {spec.depart_earliest}..{spec.return_latest}", {
            "departs": out.isoformat(), "home": back.isoformat()}

    # ---- H9 ------------------------------------------------------------------------------
    def _h9(self, itn: Itinerary, spec: TripSpec) -> Result:
        rules, seen, total = {r.code: r for r in spec.cities}, set(), 0
        for s in itn.stays:
            nights = (s.check_out - s.check_in).days
            rule = rules.get(s.city)
            if rule is None or s.city in seen:
                return False, f"{s.city} is not requested or visited twice", {}
            seen.add(s.city)
            total += nights
            if not rule.min_nights <= nights <= rule.max_nights:
                return False, f"{s.city}: {nights} nights, allowed {rule.min_nights}-{rule.max_nights}", {}
        lo, hi = spec.total_nights_min, spec.total_nights_max
        if (lo is not None and total < lo) or (hi is not None and total > hi):
            return False, f"{total} nights in total, allowed {lo}-{hi}", {}
        return True, f"{total} nights, every city within bounds", {"total_nights": total}

    # ---- H10 -----------------------------------------------------------------------------
    def _h10(self, itn: Itinerary, spec: TripSpec) -> Result:
        visited = {s.city for s in itn.stays}
        missing = [r.code for r in spec.cities if r.must and r.code not in visited]
        return not missing, f"missing must-visit: {missing}" if missing else "all must-visit cities present", {
            "visited": sorted(visited)}

    # ---- H11 -----------------------------------------------------------------------------
    def _h11(self, itn: Itinerary, spec: TripSpec) -> Result:
        for leg in itn.flights:
            f = self.flight[leg.flight_id]
            dep_utc = self._utc(f.dep_local, f.origin)
            arr_local = (dep_utc + timedelta(minutes=f.duration_min)).astimezone(
                ZoneInfo(self.city[f.dest].tz)).replace(tzinfo=None)
            if leg.dep_local != f.dep_local or leg.arr_local != arr_local or f.arr_local != arr_local:
                return False, f"{leg.flight_id}: arrival {leg.arr_local} should be {arr_local}", {}
        for a in itn.activities:
            if a.end_local - a.start_local != timedelta(minutes=self.activity[a.activity_id].duration_min):
                return False, f"{a.activity_id}: end - start differs from its duration", {}
        for s in itn.stays:
            if len(s.nightly_rates) != (s.check_out - s.check_in).days:
                return False, f"{s.hotel_id}: nights and nightly rates disagree", {}
        return True, "all time arithmetic reproduces across time zones", {}

    # ---- H12 -----------------------------------------------------------------------------
    def _h12(self, itn: Itinerary, spec: TripSpec) -> Result:
        trav = spec.travellers
        for leg in itn.flights:
            if leg.price_per_pax != self.flight[leg.flight_id].price:
                return False, f"{leg.flight_id}: price {leg.price_per_pax} is not the inventory price", {}
        for s in itn.stays:
            hotel = self.hotel[s.hotel_id]
            rates = [hotel.rate[n.isoformat()] for n in self._nights(s.check_in, s.check_out)]
            if s.nightly_rates != rates or s.total != sum(rates) * s.rooms:
                return False, f"{s.hotel_id}: rates differ from inventory", {}
        for t in itn.transfers:
            inv_t = self.transfer[t.city]
            if t.price != inv_t.price * self._vehicles(trav) or t.duration_min != inv_t.duration_min:
                return False, f"transfer in {t.city} differs from inventory", {}
        for a in itn.activities:
            if a.price_per_pax != self.activity[a.activity_id].price:
                return False, f"{a.activity_id}: price differs from inventory", {}
        total = self._recomputed_total(itn, spec)
        if itn.total_cost != total:
            return False, f"claimed total {itn.total_cost}, inventory total {total}", {}
        return True, f"every price equals inventory; total {total}", {"total": total}

    # ---- extras --------------------------------------------------------------------------
    def _x1(self, itn: Itinerary, spec: TripSpec) -> Result:
        tag = spec.tags.get("min_stars")
        if tag is not None and tag.kind == "soft":
            return True, "min_stars is a soft constraint", {}
        low = [s.hotel_id for s in itn.stays if self.hotel[s.hotel_id].stars < spec.min_stars]
        return not low, f"below {spec.min_stars} stars: {low}" if low else f"all hotels >= {spec.min_stars} stars", {}

    def _x2(self, itn: Itinerary, spec: TripSpec) -> Result:
        have_ids = {a.activity_id for a in itn.activities}
        have_tags = {self.activity[a.activity_id].tag for a in itn.activities}
        missing = [i for i in spec.required_activity_ids if i not in have_ids]
        missing += [t for t in spec.required_activity_tags if t not in have_tags]
        return not missing, f"missing: {missing}" if missing else "required activities scheduled", {}
