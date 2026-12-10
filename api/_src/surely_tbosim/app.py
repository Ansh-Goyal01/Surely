"""Mock TBO platform: TBO-shaped Air, Hotel and Sightseeing APIs on Surely's synthetic inventory.

Run: uv run --package surely-tbosim uvicorn surely_tbosim.app:app --host 127.0.0.1 --port 8010

The method names and the order of calls follow TBO's public API documentation:
  Air (Universal Air API):  Authenticate -> Search -> FareRule -> FareQuote -> [Book] -> Ticket -> GetBookingDetails
                            post-booking: GetCancellationCharges, SendChangeRequest, GetChangeRequest
  Hotel (Hotel API v2.x):   Search -> PreBook -> Book -> BookingDetail -> Cancel
  Sightseeing:              Search -> Book -> BookingDetail -> Cancel   (simplified)
Field names imitate TBO's style, but this is NOT the TBO API: prices are illustrative, inventory is
synthetic, and every behaviour here is an assumption listed in docs/TBO_MOCK.md.

Like the real Air API, there are no push notifications: a schedule change or a supplier
cancellation is only visible to whoever calls GetBookingDetails / BookingDetail. That is why
the client's polling policy, and the cost of its calls, matter.
"""

from __future__ import annotations

import os
import secrets
import threading
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from surely_inventory.tools import load_default

from surely_tbosim import market
from surely_tbosim.store import Store

START_CLOCK = datetime(2026, 12, 15, 9, 0)
TAX_SHARE = 0.15  # share of an air fare that is taxes (refunded even on non-refundable fares)
# Illustrative cost of one call, in rupees. Real TBO API pricing is contractual and not public;
# these numbers only make the polling policies comparable.
CALL_COST = {"air/Search": 1.00, "hotel/Search": 1.00, "sightseeing/Search": 0.50,
             "air/GetBookingDetails": 0.25, "hotel/BookingDetail": 0.25, "sightseeing/BookingDetail": 0.25}


class Sim:
    def __init__(self, db: str = ":memory:") -> None:
        self.inv = load_default()
        self.flight = {f.id: f for f in self.inv.flights}
        self.hotel = {h.id: h for h in self.inv.hotels}
        self.activity = {a.id: a for a in self.inv.activities}
        self.city = {c.code: c for c in self.inv.cities}
        self.store = Store(db)
        self.meter: Counter[str] = Counter(self.store.get("sim", "meter", {}))
        self.lock = threading.RLock()

    # ---- clock and bookkeeping ------------------------------------------------------------
    @property
    def now(self) -> datetime:
        return datetime.fromisoformat(self.store.get("sim", "clock", START_CLOCK.isoformat()))

    def set_now(self, t: datetime) -> None:
        self.store.put("sim", "clock", t.isoformat())

    def count(self, endpoint: str, caller: str) -> None:
        with self.lock:
            self.meter[endpoint] += 1
            self.meter[f"{caller}::{endpoint}"] += 1
            self.store.put("sim", "meter", dict(self.meter))

    def next_id(self, kind: str) -> int:
        with self.lock:
            n = int(self.store.get("seq", kind, 0)) + 1
            self.store.put("seq", kind, n)
            return n

    def reset(self) -> None:
        with self.lock:
            self.store.clear()
            self.meter.clear()

    # ---- events visible now ---------------------------------------------------------------
    @property
    def seeded_life(self) -> bool:
        return bool(self.store.get("sim", "config", {}).get("seeded_life", True))

    def scripted(self, rec: dict) -> list[dict]:
        """Scripted events match by product code (and check-in for hotels), so they also apply to a
        booking made later for the same flight or stay, e.g. after a rebooking."""
        code = rec.get("FlightId") or rec.get("HotelCode")
        out = []
        for e in self.store.all("script"):
            if e["code"] == code and (not e.get("check_in") or e["check_in"] == rec.get("CheckIn")) \
                    and e["at"] > rec.get("BookedAt", ""):
                out.append(e)
        return out

    def events(self, rec: dict) -> list[dict]:
        seeded = rec.get("seeded", self.seeded_life)  # fixed when the booking was made
        return (rec.get("life", []) if seeded else []) + rec.get("injected", []) + self.scripted(rec)

    def visible(self, rec: dict) -> list[dict]:
        now = self.now
        return sorted((e for e in self.events(rec) if datetime.fromisoformat(e["at"]) <= now), key=lambda e: e["at"])


SIM = Sim(os.environ.get("TBOSIM_DB", ":memory:"))
app = FastAPI(title="Mock TBO platform (simulated)")


def caller(req: Request) -> str:
    return req.headers.get("X-Caller", "anonymous")


def ok(**body: Any) -> dict:
    return {"Status": {"Code": 200, "Description": "Successful"}, **body}


def err(code: int, msg: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"Status": {"Code": code, "Description": msg}})


def need_token(body: dict) -> None:
    if not body.get("TokenId"):
        raise err(401, "TokenId missing: call Authenticate first")


# =========================================================================================
# Air
# =========================================================================================

def _is_lcc(flight_id: str) -> bool:
    return market.unit("lcc", flight_id) < 0.4


def _air_result(fid: str, pax: int, asof: date) -> dict:
    f = SIM.flight[fid]
    fare = market.flight_fare(f, asof)
    base = int(fare * (1 - TAX_SHARE))
    return {
        "ResultIndex": f"{fid}!{asof.isoformat()}",
        "IsLCC": _is_lcc(fid),
        "IsRefundable": f.refundable,
        "AirlineRemark": "simulated fare",
        "Fare": {"Currency": "INR", "BaseFare": base * pax, "Tax": (fare - base) * pax,
                 "PublishedFare": fare * pax, "OfferedFare": fare * pax},
        "Segments": [[{
            "FlightId": fid,
            "Origin": {"Airport": {"AirportCode": f.origin, "CityName": SIM.city[f.origin].name}, "DepTime": f.dep_local.isoformat()},
            "Destination": {"Airport": {"AirportCode": f.dest, "CityName": SIM.city[f.dest].name}, "ArrTime": f.arr_local.isoformat()},
            "Duration": f.duration_min, "SeatsAvailable": f.seats_left,
        }]],
    }


@app.post("/air/Authenticate")
def air_authenticate(body: dict, req: Request) -> dict:
    SIM.count("air/Authenticate", caller(req))
    return ok(TokenId=secrets.token_hex(16), Member={"AgencyId": body.get("ClientId", "SIMAGENCY"), "IsSimulated": True})


@app.post("/air/Search")
def air_search(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/Search", caller(req))
    seg = (body.get("Segments") or [{}])[0]
    day = date.fromisoformat(str(seg.get("PreferredDepartureTime", ""))[:10])
    pax = int(body.get("AdultCount", 1)) + int(body.get("ChildCount", 0))
    asof = SIM.now.date()
    hits = [f.id for f in SIM.inv.flights
            if f.origin == seg.get("Origin") and f.dest == seg.get("Destination") and f.dep_local.date() == day]
    return {"Response": {"ResponseStatus": 1, "TraceId": secrets.token_hex(8),
                         "Results": [[_air_result(fid, pax, asof) for fid in hits]]}}


@app.post("/air/FareRule")
def air_fare_rule(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/FareRule", caller(req))
    fid = str(body.get("ResultIndex", "")).split("!")[0]
    f = SIM.flight.get(fid)
    if f is None:
        raise err(404, "unknown ResultIndex")
    text = ("Refundable: free to cancel until departure." if f.refundable
            else "Non-refundable: the fare is lost on a voluntary cancellation; airline-initiated changes are free.")
    return {"Response": {"ResponseStatus": 1, "FareRules": [{"Origin": f.origin, "Destination": f.dest, "FareRuleDetail": text}]}}


@app.post("/air/FareQuote")
def air_fare_quote(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/FareQuote", caller(req))
    fid, _, quoted = str(body.get("ResultIndex", "")).partition("!")
    if fid not in SIM.flight:
        raise err(404, "unknown ResultIndex")
    pax = int(body.get("PaxCount", 1))
    now = SIM.now.date()
    res = _air_result(fid, pax, now)
    old = market.flight_fare(SIM.flight[fid], date.fromisoformat(quoted)) * pax if quoted else res["Fare"]["OfferedFare"]
    return {"Response": {"ResponseStatus": 1, "IsPriceChanged": old != res["Fare"]["OfferedFare"], "Results": res}}


def _air_booking(fid: str, pax: int, status: str, trace: str) -> dict:
    f = SIM.flight[fid]
    now = SIM.now
    bid = SIM.next_id("air")
    fare = market.flight_fare(f, now.date())
    rec = {
        "BookingId": bid, "PNR": f"S{bid:05d}{fid[-1]}", "TraceId": trace, "FlightId": fid, "Pax": pax,
        "Status": status, "IsLCC": _is_lcc(fid), "IsRefundable": f.refundable,
        "FarePerPax": fare, "TotalFare": fare * pax, "BookedAt": now.isoformat(),
        "TicketingDeadline": (now + timedelta(days=3)).isoformat() if status == "Booked" else None,
        "life": market.flight_life(str(bid), f, now), "injected": [], "seeded": SIM.seeded_life,
    }
    SIM.store.put("air", str(bid), rec)
    return rec


@app.post("/air/Book")
def air_book(body: dict, req: Request) -> dict:
    """Non-LCC only: creates a PNR held until the ticketing deadline; payment is taken at Ticket."""
    need_token(body)
    SIM.count("air/Book", caller(req))
    fid = str(body.get("ResultIndex", "")).split("!")[0]
    if fid not in SIM.flight:
        raise err(404, "unknown ResultIndex")
    if _is_lcc(fid):
        raise err(400, "Book is for non-LCC fares only; call Ticket directly for LCC")
    rec = _air_booking(fid, int(body.get("PaxCount", 1)), "Booked", str(body.get("TraceId", "")))
    return {"Response": {"ResponseStatus": 1, "Response": {k: rec[k] for k in ("BookingId", "PNR", "Status", "TicketingDeadline", "TotalFare")}}}


@app.post("/air/Ticket")
def air_ticket(body: dict, req: Request) -> dict:
    """LCC: ResultIndex -> PNR and ticket in one call. Non-LCC: BookingId of a held PNR -> ticket."""
    need_token(body)
    SIM.count("air/Ticket", caller(req))
    if body.get("BookingId"):
        rec = SIM.store.get("air", str(body["BookingId"]))
        if not rec:
            raise err(404, "unknown BookingId")
        if rec["Status"] != "Booked":
            raise err(409, f"booking is {rec['Status']}, not Booked")
        rec["Status"] = "Ticketed"
        SIM.store.put("air", str(rec["BookingId"]), rec)
    else:
        fid = str(body.get("ResultIndex", "")).split("!")[0]
        if fid not in SIM.flight:
            raise err(404, "unknown ResultIndex")
        rec = _air_booking(fid, int(body.get("PaxCount", 1)), "Ticketed", str(body.get("TraceId", "")))
    return {"Response": {"ResponseStatus": 1, "Response": {"BookingId": rec["BookingId"], "PNR": rec["PNR"],
                                                           "TicketStatus": "Ticketed", "TotalFare": rec["TotalFare"]}}}


def _air_view(rec: dict) -> dict:
    f = SIM.flight[rec["FlightId"]]
    dep, arr, flight_status, changed = f.dep_local, f.arr_local, "Scheduled", False
    for e in SIM.visible(rec):
        if e["kind"] == "schedule_change":
            dep += timedelta(minutes=e["delta_min"])
            arr += timedelta(minutes=e["delta_min"])
            changed = True
        elif e["kind"] == "flight_cancelled":
            flight_status = "CancelledByAirline"
    status = rec["Status"] if flight_status == "Scheduled" or rec["Status"] == "Cancelled" else "CancelledByAirline"
    return {
        "BookingId": rec["BookingId"], "PNR": rec["PNR"], "Status": status, "IsRefundable": rec["IsRefundable"],
        "TotalFare": rec["TotalFare"], "IsScheduleChanged": changed,
        "Segments": [{"FlightId": f.id, "Origin": f.origin, "Destination": f.dest,
                      "DepTime": dep.isoformat(), "ArrTime": arr.isoformat(),
                      "OriginalDepTime": f.dep_local.isoformat(), "FlightStatus": flight_status}],
    }


@app.post("/air/GetBookingDetails")
def air_booking_details(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/GetBookingDetails", caller(req))
    rec = SIM.store.get("air", str(body.get("BookingId", "")))
    if not rec and body.get("PNR"):
        rec = next((r for r in SIM.store.all("air") if r["PNR"] == body["PNR"]), None)
    if not rec:
        raise err(404, "booking not found")
    return {"Response": {"ResponseStatus": 1, "FlightItinerary": _air_view(rec)}}


def _air_charge(rec: dict) -> tuple[int, int]:
    """(cancellation charge, refund). Airline-initiated changes and cancellations are free."""
    view = _air_view(rec)
    involuntary = view["Status"] == "CancelledByAirline" or any(
        e["kind"] == "schedule_change" and abs(e["delta_min"]) >= 60 for e in SIM.visible(rec))
    if involuntary:
        return 0, rec["TotalFare"]
    charge = 0 if rec["IsRefundable"] else rec["TotalFare"]
    return charge, rec["TotalFare"] - charge


@app.post("/air/GetCancellationCharges")
def air_cancellation_charges(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/GetCancellationCharges", caller(req))
    rec = SIM.store.get("air", str(body.get("BookingId", "")))
    if not rec:
        raise err(404, "booking not found")
    charge, refund = _air_charge(rec)
    return {"Response": {"ResponseStatus": 1, "CancellationCharge": charge, "RefundAmount": refund, "Currency": "INR"}}


@app.post("/air/SendChangeRequest")
def air_send_change_request(body: dict, req: Request) -> dict:
    """RequestType 1 = full cancellation, 2 = partial cancellation, 3 = reissue. Processed by Ops:
    the first GetChangeRequest answers Pending, the next one Processed."""
    need_token(body)
    SIM.count("air/SendChangeRequest", caller(req))
    rec = SIM.store.get("air", str(body.get("BookingId", "")))
    if not rec:
        raise err(404, "booking not found")
    charge, refund = _air_charge(rec)
    crid = SIM.next_id("change")
    SIM.store.put("change", str(crid), {"ChangeRequestId": crid, "BookingId": rec["BookingId"], "RequestType": int(body.get("RequestType", 1)),
                                        "Status": "Pending", "Polls": 0, "CancellationCharge": charge, "RefundedAmount": refund,
                                        "Remarks": body.get("Remarks", ""), "RaisedAt": SIM.now.isoformat()})
    rec["Status"] = "Cancelled"
    SIM.store.put("air", str(rec["BookingId"]), rec)
    return {"Response": {"ResponseStatus": 1, "TicketCRInfo": [{"ChangeRequestId": crid, "ChangeRequestStatus": "Pending"}]}}


@app.post("/air/GetChangeRequest")
def air_get_change_request(body: dict, req: Request) -> dict:
    need_token(body)
    SIM.count("air/GetChangeRequest", caller(req))
    cr = SIM.store.get("change", str(body.get("ChangeRequestId", "")))
    if not cr:
        raise err(404, "change request not found")
    cr["Polls"] += 1
    if cr["Polls"] >= 2:
        cr["Status"] = "Processed"
    SIM.store.put("change", str(cr["ChangeRequestId"]), cr)
    return {"Response": {"ResponseStatus": 1, "ChangeRequestStatus": cr["Status"],
                         "CancellationCharge": cr["CancellationCharge"], "RefundedAmount": cr["RefundedAmount"]}}


# =========================================================================================
# Hotel
# =========================================================================================

def _promo(hid: str, asof: date) -> float:
    """Price factor from a scripted hotel promotion (sim control), 1.0 when none applies."""
    f = 1.0
    for p in SIM.store.all("promo"):
        if p["hotel_id"] == hid and p["start"] <= asof.isoformat() <= p["end"]:
            f *= p["factor"]
    return f


def _stay_total(h, ci: date, co: date, rooms: int, asof: date) -> int:
    return int(round(market.hotel_stay_total(h, ci, co, rooms, asof) * _promo(h.id, asof), -1))


def _first_night(h, ci: date, rooms: int, asof: date) -> int:
    return int(round(market.hotel_night(h, ci, asof) * rooms * _promo(h.id, asof), -1))


def _lcd(h, check_in: date) -> date | None:
    return None if h.non_refundable else check_in - timedelta(days=h.lcd_days_before)


def _hotel_room(hid: str, ci: date, co: date, rooms: int, asof: date) -> dict:
    h = SIM.hotel[hid]
    total = _stay_total(h, ci, co, rooms, asof)
    lcd = _lcd(h, ci)
    first_night = _first_night(h, ci, rooms, asof)
    after = total if h.non_refundable or h.penalty_kind == "full" else first_night
    policies = ([{"FromDate": asof.isoformat(), "ChargeType": "Fixed", "CancellationCharge": total}] if lcd is None else
                [{"FromDate": asof.isoformat(), "ChargeType": "Fixed", "CancellationCharge": 0},
                 {"FromDate": (lcd + timedelta(days=1)).isoformat(), "ChargeType": "Fixed", "CancellationCharge": after}])
    published = market.hotel_stay_total(h, ci, co, rooms, asof, deals=False)
    return {
        "Name": [f"{h.room_type} room"], "BookingCode": f"{hid}!{ci}!{co}!{rooms}!{asof}",
        "Inclusion": "Room only", "TotalFare": total, "PublishedFare": max(published, total), "TotalTax": int(total * 0.12),
        "IsRefundable": not h.non_refundable, "LastCancellationDeadline": lcd.isoformat() if lcd else None,
        "CancelPolicies": policies, "IsDeal": market.is_deal(h, asof) or _promo(hid, asof) < 1,
    }


def _parse_code(code: str) -> tuple[str, date, date, int, date]:
    try:
        hid, ci, co, rooms, asof = code.split("!")
        return hid, date.fromisoformat(ci), date.fromisoformat(co), int(rooms), date.fromisoformat(asof)
    except ValueError as exc:
        raise err(400, "malformed BookingCode") from exc


@app.post("/hotel/Search")
def hotel_search(body: dict, req: Request) -> dict:
    SIM.count("hotel/Search", caller(req))
    ci, co = date.fromisoformat(body["CheckIn"]), date.fromisoformat(body["CheckOut"])
    rooms = max(1, len(body.get("PaxRooms") or [{}]))
    codes = body.get("HotelCodes") or []
    if isinstance(codes, str):
        codes = [c for c in codes.split(",") if c]
    if not codes and body.get("CityCode"):
        codes = [h.id for h in SIM.inv.hotels if h.city == body["CityCode"]]
    asof = SIM.now.date()
    out = []
    for hid in codes:
        h = SIM.hotel.get(hid)
        nights = [ci + timedelta(i) for i in range((co - ci).days)]
        if not h or any(h.rooms.get(n.isoformat(), 0) < rooms for n in nights):
            continue
        out.append({"HotelCode": hid, "HotelName": h.name, "StarRating": h.stars, "Currency": "INR",
                    "Rooms": [_hotel_room(hid, ci, co, rooms, asof)]})
    return ok(HotelResult=out)


@app.post("/hotel/PreBook")
def hotel_prebook(body: dict, req: Request) -> dict:
    SIM.count("hotel/PreBook", caller(req))
    hid, ci, co, rooms, quoted = _parse_code(str(body.get("BookingCode", "")))
    if hid not in SIM.hotel:
        raise err(404, "unknown hotel")
    now = SIM.now.date()
    room = _hotel_room(hid, ci, co, rooms, now)
    old = _stay_total(SIM.hotel[hid], ci, co, rooms, quoted)
    return ok(IsPriceChanged=old != room["TotalFare"], HotelResult=[{"HotelCode": hid, "Rooms": [room]}])


@app.post("/hotel/Book")
def hotel_book(body: dict, req: Request) -> dict:
    SIM.count("hotel/Book", caller(req))
    hid, ci, co, rooms, _ = _parse_code(str(body.get("BookingCode", "")))
    h = SIM.hotel.get(hid)
    if not h:
        raise err(404, "unknown hotel")
    now = SIM.now
    total = _stay_total(h, ci, co, rooms, now.date())
    if body.get("TotalFare") is not None and int(body["TotalFare"]) != total:
        raise err(409, f"price changed to {total}: PreBook again")
    bid = SIM.next_id("hotel")
    lcd = _lcd(h, ci)
    rec = {"BookingId": bid, "ConfirmationNumber": f"HC{bid:06d}", "HotelCode": hid, "HotelName": h.name, "City": h.city,
           "CheckIn": ci.isoformat(), "CheckOut": co.isoformat(), "Rooms": rooms, "TotalFare": total,
           "IsRefundable": not h.non_refundable, "LastCancellationDeadline": lcd.isoformat() if lcd else None,
           "PenaltyKind": h.penalty_kind, "FirstNight": _first_night(h, ci, rooms, now.date()),
           "Status": "Confirmed", "BookedAt": now.isoformat(), "ClientReferenceId": body.get("ClientReferenceId"),
           "life": market.hotel_life(str(bid), h, ci, now), "injected": [], "seeded": SIM.seeded_life}
    SIM.store.put("hotel", str(bid), rec)
    return ok(BookingId=bid, ConfirmationNumber=rec["ConfirmationNumber"], BookingStatus="Confirmed", TotalFare=total)


def _hotel_view(rec: dict) -> dict:
    status, reconf = rec["Status"], "Pending"
    for e in SIM.visible(rec):
        if e["kind"] == "supplier_cancelled" and status != "Cancelled":
            status = "CancelledBySupplier"
        elif e["kind"] == "reconfirmed":
            reconf = "Confirmed"
        elif e["kind"] == "reconfirmation_failed":
            reconf = "Failed"
    return {k: rec[k] for k in ("BookingId", "ConfirmationNumber", "HotelCode", "HotelName", "City", "CheckIn", "CheckOut",
                                "Rooms", "TotalFare", "IsRefundable", "LastCancellationDeadline")} | {
        "BookingStatus": status, "SupplierReconfirmation": reconf}


@app.post("/hotel/BookingDetail")
def hotel_booking_detail(body: dict, req: Request) -> dict:
    SIM.count("hotel/BookingDetail", caller(req))
    rec = SIM.store.get("hotel", str(body.get("BookingId", "")))
    if not rec:
        raise err(404, "booking not found")
    return ok(BookingDetail=_hotel_view(rec))


@app.post("/hotel/Cancel")
def hotel_cancel(body: dict, req: Request) -> dict:
    SIM.count("hotel/Cancel", caller(req))
    rec = SIM.store.get("hotel", str(body.get("BookingId", "")))
    if not rec:
        raise err(404, "booking not found")
    view = _hotel_view(rec)
    today = SIM.now.date()
    lcd = rec["LastCancellationDeadline"]
    if view["BookingStatus"] == "CancelledBySupplier" or view["SupplierReconfirmation"] == "Failed":
        charge = 0
    elif lcd and today <= date.fromisoformat(lcd):
        charge = 0
    elif not rec["IsRefundable"] or rec["PenaltyKind"] == "full":
        charge = rec["TotalFare"]
    else:
        charge = rec["FirstNight"]
    rec["Status"] = "Cancelled"
    SIM.store.put("hotel", str(rec["BookingId"]), rec)
    return ok(BookingId=rec["BookingId"], BookingStatus="Cancelled", CancellationCharge=charge, RefundAmount=rec["TotalFare"] - charge)


# =========================================================================================
# Sightseeing (simplified)
# =========================================================================================

@app.post("/sightseeing/Book")
def sightseeing_book(body: dict, req: Request) -> dict:
    SIM.count("sightseeing/Book", caller(req))
    aid = str(body.get("ActivityCode", ""))
    a = SIM.activity.get(aid)
    if not a:
        raise err(404, "unknown activity")
    pax = int(body.get("PaxCount", 1))
    bid = SIM.next_id("sightseeing")
    rec = {"BookingId": bid, "ActivityCode": aid, "Date": body.get("Date"), "Pax": pax, "TotalFare": a.price * pax,
           "Status": "Confirmed", "BookedAt": SIM.now.isoformat()}
    SIM.store.put("sightseeing", str(bid), rec)
    return ok(**rec)


@app.post("/sightseeing/Cancel")
def sightseeing_cancel(body: dict, req: Request) -> dict:
    SIM.count("sightseeing/Cancel", caller(req))
    rec = SIM.store.get("sightseeing", str(body.get("BookingId", "")))
    if not rec:
        raise err(404, "booking not found")
    rec["Status"] = "Cancelled"
    SIM.store.put("sightseeing", str(rec["BookingId"]), rec)
    return ok(BookingId=rec["BookingId"], BookingStatus="Cancelled", CancellationCharge=0)


# =========================================================================================
# Simulator controls (not part of any TBO API)
# =========================================================================================

class Promo(BaseModel):
    hotel_id: str
    start: date
    end: date
    factor: float  # 0.8 = 20% off


class Script(BaseModel):
    code: str  # flight id or hotel code
    kind: str  # schedule_change | flight_cancelled | supplier_cancelled | reconfirmation_failed
    at: datetime
    delta_min: int = 0
    check_in: date | None = None  # hotels: only bookings for this check-in


class SimConfig(BaseModel):
    seeded_life: bool = True  # False: only scripted and injected events happen (a fully scripted demo)


class ClockSet(BaseModel):
    now: datetime


class Advance(BaseModel):
    days: float = 0
    hours: float = 0


class Inject(BaseModel):
    product: str  # air | hotel
    booking_id: int
    kind: str  # schedule_change | flight_cancelled | supplier_cancelled | reconfirmation_failed
    at: datetime
    delta_min: int = 0
    replace_life: bool = True  # drop the item's own seeded events so the scripted story is the only one


@app.get("/sim/clock")
def sim_clock() -> dict:
    return {"now": SIM.now.isoformat(), "simulated": True}


@app.post("/sim/clock")
def sim_set_clock(body: ClockSet) -> dict:
    SIM.set_now(body.now.replace(tzinfo=None))
    return sim_clock()


@app.post("/sim/advance")
def sim_advance(body: Advance) -> dict:
    SIM.set_now(SIM.now + timedelta(days=body.days, hours=body.hours))
    return sim_clock()


@app.post("/sim/reset")
def sim_reset() -> dict:
    SIM.reset()
    return sim_clock()


@app.post("/sim/inject")
def sim_inject(body: Inject) -> dict:
    rec = SIM.store.get(body.product, str(body.booking_id))
    if not rec:
        raise err(404, "booking not found")
    ev = {"kind": body.kind, "at": body.at.replace(tzinfo=None).isoformat()}
    if body.kind == "schedule_change":
        ev["delta_min"] = body.delta_min
    if body.replace_life:
        rec["life"] = [e for e in rec.get("life", []) if e["kind"] == "reconfirmed"] if body.product == "hotel" else []
        if body.kind == "reconfirmation_failed":
            rec["life"] = []
    rec.setdefault("injected", []).append(ev)
    SIM.store.put(body.product, str(body.booking_id), rec)
    return {"injected": ev}


@app.post("/sim/config")
def sim_config(body: SimConfig) -> dict:
    SIM.store.put("sim", "config", body.model_dump())
    return body.model_dump()


@app.post("/sim/script")
def sim_script(body: Script) -> dict:
    ev = {"code": body.code, "kind": body.kind, "at": body.at.replace(tzinfo=None).isoformat()}
    if body.kind == "schedule_change":
        ev["delta_min"] = body.delta_min
    if body.check_in:
        ev["check_in"] = body.check_in.isoformat()
    SIM.store.put("script", f"{body.code}|{body.kind}|{ev['at']}", ev)
    return {"scripted": ev}


@app.post("/sim/promo")
def sim_promo(body: Promo) -> dict:
    """Script a hotel promotion (unsold rooms pushed at a lower rate) for the demo story."""
    key = f"{body.hotel_id}|{body.start}|{body.end}"
    SIM.store.put("promo", key, body.model_dump(mode="json"))
    return {"promo": body.model_dump(mode="json")}


@app.get("/sim/meter")
def sim_meter() -> dict:
    by_caller: dict[str, dict[str, int]] = {}
    for k, n in SIM.meter.items():
        if "::" in k:
            who, ep = k.split("::", 1)
            by_caller.setdefault(who, {})[ep] = n
    cost = {who: round(sum(CALL_COST.get(ep, 0) * n for ep, n in eps.items()), 2) for who, eps in by_caller.items()}
    return {"calls": {k: v for k, v in SIM.meter.items() if "::" not in k}, "by_caller": by_caller,
            "illustrative_cost_inr": cost, "unit_cost_inr": CALL_COST,
            "note": "Illustrative per-call costs; real TBO API pricing is contractual and not public."}


@app.get("/sim/events")
def sim_events() -> dict:
    """God view for tests and the demo narrator: every scheduled event, visible or not."""
    out = []
    for product in ("air", "hotel"):
        for rec in SIM.store.all(product):
            for e in SIM.events(rec):
                out.append({"product": product, "booking_id": rec["BookingId"], **e})
    return {"now": SIM.now.isoformat(), "events": sorted(out, key=lambda e: e["at"])}


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "mock TBO platform", "simulated": True, "now": SIM.now.isoformat()}
