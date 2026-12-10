"""Unit + mutation tests for the independent checker: one corruption per constraint ID."""

from datetime import datetime, time, timedelta

import pytest
from surely_checker import Checker
from surely_models import CityRule
from surely_solver.samples import make_spec

SPEC = make_spec(("PAR", "ROM", "BCN"), nights=8, required_activity_tags=["museums"])
CONNECTION_SPEC = make_spec(("FLR",), nights=3, max_city_nights=3)  # no direct DEL-FLR flight


@pytest.fixture(scope="module")
def valid(engine):
    resp = engine.plan(SPEC)
    assert resp.status == "ok", resp.note
    return resp.itineraries[0]  # cheapest: low stars, so the X1 mutation always bites


@pytest.fixture(scope="module")
def connection(engine):
    resp = engine.plan(CONNECTION_SPEC)
    assert resp.status == "ok", resp.note
    itn = resp.itineraries[0]
    assert len(itn.flights) >= 3, "DEL->FLR must be a connection"
    return itn


def failed(inv, itn, spec):
    return Checker(inv).check(itn, spec).failed_ids


def test_a_valid_itinerary_passes_every_check(inv, valid):
    card = Checker(inv).check(valid, SPEC)
    assert card.passed, [(c.id, c.detail) for c in card.checks if not c.passed]
    assert {c.id for c in card.checks} >= {f"H{i}" for i in range(1, 13)}


# ---- one mutation per hard constraint ------------------------------------------------------
def test_h1_catches_a_missing_hotel_stay(inv, valid):
    assert "H1" in failed(inv, valid.model_copy(update={"stays": valid.stays[1:]}), SPEC)


def test_h2_catches_a_connection_shorter_than_mct(inv, connection):
    short = inv.model_copy(update={"cities": [
        c.model_copy(update={"mct_minutes": 900}) if c.hub else c for c in inv.cities]})
    assert "H2" in failed(short, connection, CONNECTION_SPEC)


def test_h3_catches_checking_in_before_the_hotel_opens(inv, valid):
    used = {s.hotel_id for s in valid.stays}
    late = inv.model_copy(update={"hotels": [
        h.model_copy(update={"checkin_time": time(23, 59)}) if h.id in used else h for h in inv.hotels]})
    assert "H3" in failed(late, valid, SPEC)


def test_h4_catches_an_activity_outside_opening_hours(inv, valid):
    a = valid.activities[0]
    early = a.model_copy(update={"start_local": datetime.combine(a.day, time(3, 0)),
                                 "end_local": datetime.combine(a.day, time(3, 0)) + (a.end_local - a.start_local)})
    assert "H4" in failed(inv, valid.model_copy(update={"activities": [early, *valid.activities[1:]]}), SPEC)


def test_h5_catches_a_blown_budget(inv, valid):
    assert "H5" in failed(inv, valid, SPEC.model_copy(update={"budget": 1}))


def test_h6_catches_too_few_rooms(inv, valid):
    broken = valid.stays[0].model_copy(update={"rooms": 0})
    assert "H6" in failed(inv, valid.model_copy(update={"stays": [broken, *valid.stays[1:]]}), SPEC)


def test_h7_catches_a_sold_out_flight(inv, valid):
    used = {leg.flight_id for leg in valid.flights}
    sold = inv.model_copy(update={"flights": [
        f.model_copy(update={"seats_left": 0}) if f.id in used else f for f in inv.flights]})
    assert "H7" in failed(sold, valid, SPEC)


def test_h8_catches_a_late_return(inv, valid):
    assert "H8" in failed(inv, valid, SPEC.model_copy(update={"return_latest": SPEC.depart_earliest + timedelta(days=2)}))


def test_h9_catches_nights_out_of_bounds(inv, valid):
    strict = SPEC.model_copy(update={"cities": [
        CityRule(code=c.code, must=True, min_nights=9, max_nights=10) for c in SPEC.cities]})
    assert "H9" in failed(inv, valid, strict)


def test_h10_catches_a_missing_must_visit_city(inv, valid):
    more = SPEC.model_copy(update={"cities": [*SPEC.cities, CityRule(code="VIE", must=True)]})
    assert "H10" in failed(inv, valid, more)


def test_h11_catches_a_timezone_arithmetic_error(inv, valid):
    leg = valid.flights[0].model_copy(update={"arr_local": valid.flights[0].arr_local + timedelta(hours=1)})
    assert "H11" in failed(inv, valid.model_copy(update={"flights": [leg, *valid.flights[1:]]}), SPEC)


def test_h12_catches_an_invented_price(inv, valid):
    leg = valid.flights[0].model_copy(update={"price_per_pax": valid.flights[0].price_per_pax - 1})
    assert "H12" in failed(inv, valid.model_copy(update={"flights": [leg, *valid.flights[1:]]}), SPEC)


def test_x1_catches_hotels_below_the_minimum_stars(inv, valid):
    assert "X1" in failed(inv, valid, SPEC.model_copy(update={"min_stars": 5}))


def test_x2_catches_a_missing_required_activity(inv, valid):
    assert "X2" in failed(inv, valid, SPEC.model_copy(update={"required_activity_ids": ["A-PAR-1"]}))


def test_garbage_does_not_crash_the_checker(inv, valid):
    broken = valid.flights[0].model_copy(update={"flight_id": "F-NOPE"})
    card = Checker(inv).check(valid.model_copy(update={"flights": [broken]}), SPEC)
    assert not card.passed
