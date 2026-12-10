"""The exact surface of TBO's APIs that Surely depends on.

Every call Surely makes after a booking goes through `TBOClient` (client.py). This table lists, per TBO method,
the request fields Surely sends and the response fields Surely reads. `tests/test_tbo_contract.py` runs the whole
post-booking journey against the mock and fails if Surely calls a method that is not listed here, sends a field
that is not listed, or reads a field the mock does not return. So this table is complete by construction: moving
to TBO's live APIs means mapping exactly these fields, in one class, and nothing else in the engine changes.

Paths: `a.b` is a key, `[0]` an index, `[]` any element of a list.
"""

from __future__ import annotations

import re
from typing import Any

CONTRACT: dict[str, dict[str, Any]] = {
    # ---- Air (TBO Universal Air API) ------------------------------------------------------------------------------
    "/air/Authenticate": {
        "tbo": "Authenticate", "when": "once per session",
        "sends": ["ClientId", "UserName", "Password"],
        "reads": ["TokenId"],
    },
    "/air/Search": {
        "tbo": "Search", "when": "booking: find the exact flight the solver chose",
        "sends": ["TokenId", "AdultCount", "ChildCount", "JourneyType", "Segments[].Origin", "Segments[].Destination",
                  "Segments[].PreferredDepartureTime"],
        "reads": ["Response.Results[0][].ResultIndex", "Response.Results[0][].Segments[0][0].FlightId"],
    },
    "/air/FareQuote": {
        "tbo": "FareQuote", "when": "booking: re-price and learn LCC or not, refundable or not",
        "sends": ["TokenId", "ResultIndex", "PaxCount"],
        "reads": ["Response.Results.IsLCC", "Response.Results.IsRefundable"],
    },
    "/air/Book": {
        "tbo": "Book", "when": "booking, non-LCC fares: hold the seat",
        "sends": ["TokenId", "ResultIndex", "PaxCount"],
        "reads": ["Response.Response.BookingId"],
    },
    "/air/Ticket": {
        "tbo": "Ticket", "when": "booking: issue the ticket (LCC directly, non-LCC after Book)",
        "sends": ["TokenId", "PaxCount", "ResultIndex", "BookingId"],
        "reads": ["Response.Response.BookingId", "Response.Response.PNR", "Response.Response.TotalFare"],
    },
    "/air/GetBookingDetails": {
        "tbo": "GetBookingDetails", "when": "watching: the only way to see a retime or an airline cancellation",
        "sends": ["TokenId", "BookingId"],
        "reads": ["Response.FlightItinerary.Status", "Response.FlightItinerary.Segments[0].FlightStatus",
                  "Response.FlightItinerary.Segments[0].DepTime", "Response.FlightItinerary.Segments[0].ArrTime"],
    },
    "/air/SendChangeRequest": {
        "tbo": "SendChangeRequest", "when": "applying a fix: cancel a flight (processed by TBO Ops)",
        "sends": ["TokenId", "BookingId", "RequestType", "CancellationType", "Remarks"],
        "reads": ["Response.TicketCRInfo[0].ChangeRequestId"],
    },
    "/air/GetChangeRequest": {
        "tbo": "GetChangeRequestStatus", "when": "applying a fix: wait until Ops has processed the cancellation",
        "sends": ["TokenId", "ChangeRequestId"],
        "reads": ["Response.ChangeRequestStatus", "Response.CancellationCharge"],
    },
    # ---- Hotel (TBO Hotel API v2) ---------------------------------------------------------------------------------
    "/hotel/Search": {
        "tbo": "Search", "when": "booking (one hotel) and watching (one city-wide search: price drops and upgrades)",
        "sends": ["CheckIn", "CheckOut", "HotelCodes", "CityCode", "GuestNationality", "PaxRooms[].Adults",
                  "PaxRooms[].Children", "IsDetailedResponse"],
        "reads": ["HotelResult[].HotelCode", "HotelResult[].Rooms[0].BookingCode", "HotelResult[].Rooms[0].TotalFare",
                  "HotelResult[].Rooms[0].PublishedFare"],
    },
    "/hotel/PreBook": {
        "tbo": "PreBook", "when": "booking and rebooking: the live price and cancellation terms",
        "sends": ["BookingCode", "PaymentMode"],
        "reads": ["HotelResult[0].Rooms[0].BookingCode", "HotelResult[0].Rooms[0].TotalFare",
                  "HotelResult[0].Rooms[0].IsRefundable", "HotelResult[0].Rooms[0].LastCancellationDeadline"],
    },
    "/hotel/Book": {
        "tbo": "Book", "when": "booking and rebooking (always book the new room before releasing the old one)",
        "sends": ["BookingCode", "TotalFare", "ClientReferenceId", "BookingType", "PaymentMode"],
        "reads": ["BookingId", "ConfirmationNumber", "TotalFare"],
    },
    "/hotel/BookingDetail": {
        "tbo": "BookingDetail", "when": "watching: supplier cancellations and reconfirmation",
        "sends": ["BookingId"],
        "reads": ["BookingDetail.BookingStatus", "BookingDetail.SupplierReconfirmation"],
    },
    "/hotel/Cancel": {
        "tbo": "Cancel", "when": "applying a fix or a price-drop rebook: release the old room",
        "sends": ["BookingId"],
        "reads": ["CancellationCharge"],
    },
    # ---- Sightseeing ----------------------------------------------------------------------------------------------
    "/sightseeing/Book": {
        "tbo": "Book", "when": "booking an activity, and the traveller app's one-tap bookings",
        "sends": ["ActivityCode", "Date", "PaxCount"],
        "reads": ["BookingId", "TotalFare"],
    },
    "/sightseeing/Cancel": {
        "tbo": "Cancel", "when": "applying a fix that drops an activity",
        "sends": ["BookingId"],
        "reads": ["CancellationCharge"],
    },
}

# Status values Surely reacts to. The mock uses these names; on the live API they map to TBO's status codes.
STATUS_VALUES = {
    "air.Status": ["CancelledByAirline"],
    "air.FlightStatus": ["Cancelled"],
    "hotel.BookingStatus": ["CancelledBySupplier"],
    "hotel.SupplierReconfirmation": ["Confirmed", "Failed"],
    "air.ChangeRequestStatus": ["Pending", "Processed"],
}


def resolve(doc: Any, path: str) -> list[Any]:
    """Every value at `path` in `doc` (an empty list when the path does not exist)."""
    vals = [doc]
    for tok in re.findall(r"[^.\[\]]+|\[\d*\]", path):
        nxt: list[Any] = []
        for v in vals:
            if tok == "[]":
                if isinstance(v, list):
                    nxt.extend(v)
            elif tok.startswith("["):
                i = int(tok[1:-1])
                if isinstance(v, list) and len(v) > i:
                    nxt.append(v[i])
            elif isinstance(v, dict) and tok in v:
                nxt.append(v[tok])
        vals = nxt
    return vals
