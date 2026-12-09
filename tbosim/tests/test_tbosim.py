from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from surely_tbosim.app import SIM, app


@pytest.fixture()
def c():
    SIM.reset()
    return TestClient(app)


def test_air_lcc_and_non_lcc_flows_follow_tbo_order(c):
    tok = c.post("/air/Authenticate", json={"ClientId": "x"}).json()["TokenId"]
    res = c.post("/air/Search", json={"TokenId": tok, "AdultCount": 2, "Segments": [
        {"Origin": "DEL", "Destination": "PAR", "PreferredDepartureTime": "2027-06-10T00:00:00"}]}).json()
    results = res["Response"]["Results"][0]
    assert results, "flights exist on this route and day"
    for r in results:
        q = c.post("/air/FareQuote", json={"TokenId": tok, "ResultIndex": r["ResultIndex"], "PaxCount": 2}).json()
        assert q["Response"]["IsPriceChanged"] is False
        if r["IsLCC"]:
            t = c.post("/air/Ticket", json={"TokenId": tok, "ResultIndex": r["ResultIndex"], "PaxCount": 2}).json()
        else:
            b = c.post("/air/Book", json={"TokenId": tok, "ResultIndex": r["ResultIndex"], "PaxCount": 2}).json()
            assert b["Response"]["Response"]["Status"] == "Booked"
            t = c.post("/air/Ticket", json={"TokenId": tok, "BookingId": b["Response"]["Response"]["BookingId"]}).json()
        assert t["Response"]["Response"]["TicketStatus"] == "Ticketed"
    assert c.post("/air/Search", json={"Segments": []}).status_code == 401


def test_schedule_change_is_only_visible_after_it_happens(c):
    tok = c.post("/air/Authenticate", json={}).json()["TokenId"]
    t = c.post("/air/Ticket", json={"TokenId": tok, "ResultIndex": "F-PARROM-0601-0", "PaxCount": 1}).json()
    bid = t["Response"]["Response"]["BookingId"]
    c.post("/sim/inject", json={"product": "air", "booking_id": bid, "kind": "schedule_change",
                                "at": "2027-03-01T10:00:00", "delta_min": 80})
    view = lambda: c.post("/air/GetBookingDetails", json={"TokenId": tok, "BookingId": bid}).json()["Response"]["FlightItinerary"]
    assert view()["IsScheduleChanged"] is False
    c.post("/sim/clock", json={"now": "2027-03-02T09:00:00"})
    v = view()
    assert v["IsScheduleChanged"] is True
    assert v["Segments"][0]["DepTime"] == "2027-06-01T10:10:00"
    # an airline retime of 60+ minutes makes cancellation free (involuntary)
    ch = c.post("/air/GetCancellationCharges", json={"TokenId": tok, "BookingId": bid}).json()["Response"]
    assert ch["CancellationCharge"] == 0


def test_hotel_price_moves_and_cancellation_is_free_until_the_deadline(c):
    found = c.post("/hotel/Search", json={"CheckIn": "2027-06-12", "CheckOut": "2027-06-15", "CityCode": "ROM"}).json()
    hotel = next(h for h in found["HotelResult"] if h["Rooms"][0]["IsRefundable"])
    body = {"CheckIn": "2027-06-12", "CheckOut": "2027-06-15", "HotelCodes": [hotel["HotelCode"]], "PaxRooms": [{"Adults": 2}]}
    room = hotel["Rooms"][0]
    pre = c.post("/hotel/PreBook", json={"BookingCode": room["BookingCode"]}).json()
    assert pre["IsPriceChanged"] is False
    b = c.post("/hotel/Book", json={"BookingCode": room["BookingCode"], "TotalFare": room["TotalFare"]}).json()
    prices = set()
    for month in range(1, 6):
        c.post("/sim/clock", json={"now": f"2027-0{month}-10T09:00:00"})
        prices.add(c.post("/hotel/Search", json=body).json()["HotelResult"][0]["Rooms"][0]["TotalFare"])
    assert len(prices) > 1, "live prices move over time"
    cancel = c.post("/hotel/Cancel", json={"BookingId": b["BookingId"]}).json()
    lcd = room["LastCancellationDeadline"]
    assert lcd and "2027-05-10" <= lcd  # refundable, still before its deadline in May
    assert cancel["CancellationCharge"] == 0


def test_hotel_reconfirmation_failure_shows_in_booking_detail(c):
    found = c.post("/hotel/Search", json={"CheckIn": "2027-06-12", "CheckOut": "2027-06-14", "CityCode": "PAR"}).json()
    room = found["HotelResult"][0]["Rooms"][0]
    bid = c.post("/hotel/Book", json={"BookingCode": room["BookingCode"]}).json()["BookingId"]
    c.post("/sim/inject", json={"product": "hotel", "booking_id": bid, "kind": "reconfirmation_failed", "at": "2027-06-05T10:00:00"})
    c.post("/sim/clock", json={"now": "2027-06-06T09:00:00"})
    d = c.post("/hotel/BookingDetail", json={"BookingId": bid}).json()["BookingDetail"]
    assert d["SupplierReconfirmation"] == "Failed"


def test_change_request_is_processed_by_ops_on_a_later_poll(c):
    tok = c.post("/air/Authenticate", json={}).json()["TokenId"]
    bid = c.post("/air/Ticket", json={"TokenId": tok, "ResultIndex": "F-PARROM-0601-0"}).json()["Response"]["Response"]["BookingId"]
    cr = c.post("/air/SendChangeRequest", json={"TokenId": tok, "BookingId": bid, "RequestType": 1}).json()
    crid = cr["Response"]["TicketCRInfo"][0]["ChangeRequestId"]
    first = c.post("/air/GetChangeRequest", json={"TokenId": tok, "ChangeRequestId": crid}).json()["Response"]
    second = c.post("/air/GetChangeRequest", json={"TokenId": tok, "ChangeRequestId": crid}).json()["Response"]
    assert (first["ChangeRequestStatus"], second["ChangeRequestStatus"]) == ("Pending", "Processed")


def test_meter_counts_calls_by_caller(c):
    c.post("/hotel/Search", json={"CheckIn": "2027-06-12", "CheckOut": "2027-06-13", "HotelCodes": ["H-ROM-1"]},
           headers={"X-Caller": "surely-watch"})
    m = c.get("/sim/meter").json()
    assert m["by_caller"]["surely-watch"]["hotel/Search"] == 1
    assert m["illustrative_cost_inr"]["surely-watch"] == 1.0
