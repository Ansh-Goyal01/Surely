"""Client for TBO-shaped supplier APIs (today: the mock TBO platform in `tbosim/`).

Everything Surely does after a booking goes through this one class, so pointing it at the real
TBO endpoints is an adapter change, not a rewrite: the method names and call order are TBO's.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any

import httpx

CALLER = "surely-watch"


class SupplierError(RuntimeError):
    pass


class TBOClient:
    def __init__(self, base_url: str | None = None, http: httpx.Client | None = None) -> None:
        """`http` lets tests pass an in-process client (e.g. a TestClient over the mock app)."""
        url = base_url or os.environ.get("TBO_URL", "http://127.0.0.1:8010")
        self.http = http or httpx.Client(base_url=url, timeout=20.0)
        self.http.headers["X-Caller"] = CALLER
        self._token: str | None = None
        self.calls = 0

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        r = self.http.post(path, json=body)
        if r.status_code >= 400:
            raise SupplierError(f"{path}: {r.status_code} {r.text[:200]}")
        return r.json()

    @property
    def token(self) -> str:
        if self._token is None:
            self._token = self._post("/air/Authenticate", {"ClientId": "SURELY", "UserName": "surely", "Password": "sim"})["TokenId"]
        return self._token

    # ---- air ------------------------------------------------------------------------------
    def air_search(self, origin: str, dest: str, day: date, pax: int) -> list[dict]:
        out = self._post("/air/Search", {"TokenId": self.token, "AdultCount": pax, "ChildCount": 0, "JourneyType": 1,
                                         "Segments": [{"Origin": origin, "Destination": dest,
                                                       "PreferredDepartureTime": f"{day.isoformat()}T00:00:00"}]})
        return out["Response"]["Results"][0]

    def fare_quote(self, result_index: str, pax: int) -> dict:
        return self._post("/air/FareQuote", {"TokenId": self.token, "ResultIndex": result_index, "PaxCount": pax})["Response"]

    def air_book(self, result_index: str, pax: int) -> dict:
        return self._post("/air/Book", {"TokenId": self.token, "ResultIndex": result_index, "PaxCount": pax})["Response"]["Response"]

    def air_ticket(self, *, result_index: str | None = None, booking_id: int | None = None, pax: int = 1) -> dict:
        body: dict[str, Any] = {"TokenId": self.token, "PaxCount": pax}
        body |= {"BookingId": booking_id} if booking_id else {"ResultIndex": result_index}
        return self._post("/air/Ticket", body)["Response"]["Response"]

    def air_details(self, booking_id: int) -> dict:
        return self._post("/air/GetBookingDetails", {"TokenId": self.token, "BookingId": booking_id})["Response"]["FlightItinerary"]

    def air_cancellation_charges(self, booking_id: int) -> dict:
        return self._post("/air/GetCancellationCharges", {"TokenId": self.token, "BookingId": booking_id})["Response"]

    def air_cancel(self, booking_id: int, remarks: str) -> dict:
        """SendChangeRequest (full cancellation), then poll GetChangeRequest until Ops has processed it."""
        cr = self._post("/air/SendChangeRequest", {"TokenId": self.token, "BookingId": booking_id, "RequestType": 1,
                                                   "CancellationType": 3, "Remarks": remarks})
        crid = cr["Response"]["TicketCRInfo"][0]["ChangeRequestId"]
        for _ in range(5):
            st = self._post("/air/GetChangeRequest", {"TokenId": self.token, "ChangeRequestId": crid})["Response"]
            if st["ChangeRequestStatus"] == "Processed":
                return st | {"ChangeRequestId": crid}
        raise SupplierError(f"change request {crid} still pending")

    # ---- hotel ----------------------------------------------------------------------------
    def hotel_search(self, hotel_id: str, check_in: date, check_out: date, rooms: int) -> dict | None:
        out = self._post("/hotel/Search", {"CheckIn": check_in.isoformat(), "CheckOut": check_out.isoformat(),
                                           "HotelCodes": [hotel_id], "GuestNationality": "IN",
                                           "PaxRooms": [{"Adults": 2, "Children": 0}] * rooms, "IsDetailedResponse": False})
        hits = out.get("HotelResult") or []
        return hits[0]["Rooms"][0] if hits else None

    def hotel_search_city(self, city: str, check_in: date, check_out: date, rooms: int) -> list[dict]:
        """One call returns every hotel with rooms in the city: Surely uses it to check its own booking's
        price and to look for premium rooms on offer, for the price of a single search."""
        out = self._post("/hotel/Search", {"CheckIn": check_in.isoformat(), "CheckOut": check_out.isoformat(),
                                           "CityCode": city, "GuestNationality": "IN",
                                           "PaxRooms": [{"Adults": 2, "Children": 0}] * rooms, "IsDetailedResponse": False})
        return out.get("HotelResult") or []

    def hotel_prebook(self, booking_code: str) -> dict:
        return self._post("/hotel/PreBook", {"BookingCode": booking_code, "PaymentMode": "Limit"})

    def hotel_book(self, booking_code: str, total: int, ref: str) -> dict:
        return self._post("/hotel/Book", {"BookingCode": booking_code, "TotalFare": total, "ClientReferenceId": ref,
                                          "BookingType": "Voucher", "PaymentMode": "Limit"})

    def hotel_detail(self, booking_id: int) -> dict:
        return self._post("/hotel/BookingDetail", {"BookingId": booking_id})["BookingDetail"]

    def hotel_cancel(self, booking_id: int) -> dict:
        return self._post("/hotel/Cancel", {"BookingId": booking_id})

    # ---- sightseeing ----------------------------------------------------------------------
    def activity_book(self, activity_id: str, day: date, pax: int) -> dict:
        return self._post("/sightseeing/Book", {"ActivityCode": activity_id, "Date": day.isoformat(), "PaxCount": pax})

    def activity_cancel(self, booking_id: int) -> dict:
        return self._post("/sightseeing/Cancel", {"BookingId": booking_id})

    # ---- simulator controls (never used against a real supplier) ---------------------------
    def sim_now(self) -> datetime:
        return datetime.fromisoformat(self.http.get("/sim/clock").json()["now"])

    def sim_set(self, now: datetime) -> None:
        self.http.post("/sim/clock", json={"now": now.isoformat()})

    def sim_reset(self) -> None:
        self.http.post("/sim/reset")
        self._token = None

    def sim_inject(self, **body: Any) -> dict:
        return self.http.post("/sim/inject", json=body).json()

    def sim_script(self, **body: Any) -> dict:
        return self.http.post("/sim/script", json=body).json()

    def sim_config(self, **body: Any) -> dict:
        return self.http.post("/sim/config", json=body).json()

    def sim_promo(self, **body: Any) -> dict:
        return self.http.post("/sim/promo", json=body).json()

    def sim_meter(self) -> dict:
        return self.http.get("/sim/meter").json()

    def sim_events(self) -> dict:
        return self.http.get("/sim/events").json()
