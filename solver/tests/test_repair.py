"""Phase 3 gate: guard flags broken bookings; repair keeps what it can, pays the fewest penalties,
and every repaired plan passes the independent checker."""

from datetime import date, timedelta

import pytest
from surely_solver.planner import plan
from surely_solver.disruption import Disruption, closed_days
from surely_solver.guard import severity_for
from surely_solver.samples import make_spec


def _non_paris_nonrefundable(engine, itn):
    return {s.hotel_id for s in itn.stays if s.city != "PAR" and engine.cat.hotel[s.hotel_id].non_refundable}


@pytest.fixture(scope="module")
def booked(engine):
    """A booked trip through Paris that also holds at least one non-refundable stay elsewhere."""
    for day in range(6, 16):
        spec = make_spec(("PAR", "ROM", "BCN"), nights=9, depart=date(2027, 6, day))
        # The proven-optimal cheapest plan is deterministic; a time-limited plan varies with machine load.
        itn = plan(spec, engine.cat, "cheapest", time_limit=30, workers=8).itinerary
        if itn and any(s.city == "PAR" for s in itn.stays) and _non_paris_nonrefundable(engine, itn):
            return spec, itn
    pytest.fail("no itinerary with a Paris stay and a non-refundable stay elsewhere")


def paris_closed(itn, at):
    paris = next(s for s in itn.stays if s.city == "PAR")
    return Disruption(kind="city_closed", city="PAR", start=paris.check_in, end=paris.check_out - timedelta(days=1), at=at)


def test_guard_flags_a_trip_whose_hotel_city_is_closed(engine, booked):
    _, itn = booked
    alert = engine.guard(itn, paris_closed(itn, date(2027, 5, 1)))

    assert alert is not None
    assert next(s.hotel_id for s in itn.stays if s.city == "PAR") in alert.affected_items
    assert alert.money_at_risk > 0


def test_guard_ignores_a_disruption_elsewhere(engine, booked):
    _, itn = booked
    far = Disruption(kind="city_closed", city="DPS", start=date(2027, 6, 20), end=date(2027, 6, 22), at=date(2027, 5, 1))

    assert engine.guard(itn, far) is None
    assert engine.repair(booked[0], itn, far).status == "unaffected"


def test_severity_rules():
    assert severity_for(1, 0) == "critical"
    assert severity_for(10, 0) == "high"
    assert severity_for(60, 150_000) == "high"
    assert severity_for(60, 50_000) == "medium"
    assert severity_for(60, 1_000) == "low"


def test_paris_closed_keeps_every_non_refundable_stay_elsewhere(engine, booked, capsys):
    spec, itn = booked
    d = paris_closed(itn, date(2027, 6, 1))

    resp = engine.repair(spec, itn, d)
    with capsys.disabled():
        by = {c.name: c for c in resp.comparison}
        print(f"\n[repair] status={resp.status} time={resp.seconds}s penalties={resp.proposal.penalties_paid} "
              f"delta={resp.proposal.price_delta} changed={resp.proposal.change_count} "
              f"| cancel_refund penalties={by['cancel_refund'].penalties} naive changed={by['naive_replan'].changed_items}")

    assert resp.status == "ok"
    prop = resp.proposal
    assert prop.proof and prop.proof.passed and prop.itinerary.proof.passed
    closed = set(closed_days(d))
    for s in prop.itinerary.stays:
        nights = {s.check_in + timedelta(i) for i in range((s.check_out - s.check_in).days)}
        assert not (s.city == "PAR" and nights & closed), "no night may be spent in the closed city"
    assert _non_paris_nonrefundable(engine, itn) <= set(prop.kept), "all non-refundable stays elsewhere are kept"
    by = {c.name: c for c in resp.comparison}
    assert by["surely_repair"].trip_retained and by["surely_repair"].gtv_retained > 0
    assert by["surely_repair"].penalties <= by["cancel_refund"].penalties
    # Penalties are what the repair objective minimises, so that is the claim we assert. Change counts
    # are reported, not asserted: the objective trades them against cost and utility, and the naive
    # baseline is a time-limited solve whose change count varies between runs (observed 4 to 6).
    assert by["surely_repair"].penalties <= by["naive_replan"].penalties
    assert resp.seconds < 5.0


def test_a_cancelled_flight_is_rerouted_without_a_penalty(engine, booked):
    spec, itn = booked
    victim = itn.flights[0].flight_id
    d = Disruption(kind="flight_cancelled", flight_ids=[victim], at=date(2027, 5, 20))

    resp = engine.repair(spec, itn, d)

    assert resp.status == "ok"
    assert resp.proposal.penalties_paid == 0, "airline-cancelled flights are refunded in full"
    assert victim not in {leg.flight_id for leg in resp.proposal.itinerary.flights}
    assert resp.proposal.itinerary.proof.passed


def test_an_overbooked_hotel_is_replaced_and_the_rest_kept(engine, booked):
    spec, itn = booked
    victim = itn.stays[0].hotel_id
    d = Disruption(kind="hotel_overbooked", hotel_ids=[victim], at=date(2027, 5, 20))

    resp = engine.repair(spec, itn, d)

    assert resp.status == "ok"
    assert victim not in {s.hotel_id for s in resp.proposal.itinerary.stays}
    assert len(resp.proposal.kept) >= len(itn.flights) // 2
    assert resp.proposal.itinerary.proof.passed


def test_locked_user_items_survive_the_repair(engine, booked):
    spec, itn = booked
    keep_hotel = next(s.hotel_id for s in itn.stays if s.city != "PAR")
    resp = engine.repair(spec, itn, paris_closed(itn, date(2027, 6, 1)), keep=frozenset({keep_hotel}))

    assert resp.status == "ok"
    assert keep_hotel in {s.hotel_id for s in resp.proposal.itinerary.stays}
