"""Day-plan edits (B-005): lock an activity, swap it for another, move it to another day.

Each one is a minimal-change re-solve through the same path as every other edit, so the result is proved by the
independent checker and nothing changes until the traveller confirms.
"""

from __future__ import annotations

from datetime import date

import pytest
from surely_solver.product.brief import Brief, BriefCity
from surely_solver.product.day_edits import DayEdit, alternatives, apply_day_edit, movable_days
from surely_solver.product.labels import Labeler
from surely_solver.product.workspace import plan_workspace

TODAY = date(2026, 11, 9)


@pytest.fixture(scope="module")
def lab(engine):
    return Labeler(engine.cat)


@pytest.fixture(scope="module")
def brief():
    return Brief(adults=2, nights=10, cities=[BriefCity(code=c) for c in ("ROM", "FLR", "BCN")], budget=400_000,
                 interests=["museums", "food"])


@pytest.fixture(scope="module")
def trip(engine, lab, brief):
    wp = plan_workspace(engine, lab, brief, today=TODAY)
    return next(o.itinerary for o in wp.options if o.itinerary.label == "best_experience")


def _ids(itn):
    return {a.activity_id for a in itn.activities}


def test_locking_keeps_the_activity_and_unlocking_releases_it(engine, lab, brief, trip):
    target = sorted(trip.activities, key=lambda a: a.start_local)[0].activity_id
    locked = apply_day_edit(engine, brief, trip, DayEdit(op="lock", activity_id=target), today=TODAY, lab=lab)
    assert locked.status == "ok" and target in _ids(locked.itinerary)
    assert any(m.activity_id == target for m in locked.brief.must_do)
    freed = apply_day_edit(engine, locked.brief, locked.itinerary, DayEdit(op="unlock", activity_id=target), today=TODAY, lab=lab)
    assert freed.status == "ok" and not any(m.activity_id == target for m in freed.brief.must_do)


def test_alternatives_are_in_the_same_city_and_not_already_in_the_trip(engine, lab, brief, trip):
    act = trip.activities[0]
    alts = alternatives(engine.cat, lab, brief, trip, act.activity_id)
    assert alts and all(a.activity_id not in _ids(trip) for a in alts)
    assert all(engine.cat.activity[a.activity_id].city == act.city for a in alts)
    assert all(a.name and a.price >= 0 for a in alts)


def test_swap_removes_the_old_activity_adds_the_new_one_and_stays_valid(engine, lab, brief, trip):
    old = trip.activities[0].activity_id
    for alt in alternatives(engine.cat, lab, brief, trip, old):
        r = apply_day_edit(engine, brief, trip, DayEdit(op="swap", activity_id=old, to_activity_id=alt.activity_id),
                           today=TODAY, lab=lab)
        if r.status == "ok":
            assert old not in _ids(r.itinerary) and alt.activity_id in _ids(r.itinerary)
            assert r.itinerary.proof.passed and r.checks_passed == r.checks_total == 12
            assert old in r.brief.avoid_activities
            return
    pytest.fail("no alternative could be swapped in")


def test_a_swap_leaves_flights_and_hotels_alone(engine, lab, brief, trip):
    old = trip.activities[0].activity_id
    for alt in alternatives(engine.cat, lab, brief, trip, old):
        r = apply_day_edit(engine, brief, trip, DayEdit(op="swap", activity_id=old, to_activity_id=alt.activity_id),
                           today=TODAY, lab=lab)
        if r.status == "ok":
            assert {f.flight_id for f in r.itinerary.flights} == {f.flight_id for f in trip.flights}
            assert {(s.city, s.hotel_id) for s in r.itinerary.stays} == {(s.city, s.hotel_id) for s in trip.stays}
            return
    pytest.fail("no alternative could be swapped in")


def test_a_swapped_out_activity_never_comes_back(engine, lab, brief, trip):
    old = trip.activities[0].activity_id
    avoided = brief.model_copy(update={"avoid_activities": [old]})
    r = apply_day_edit(engine, avoided, trip, DayEdit(op="lock", activity_id=trip.activities[1].activity_id), today=TODAY, lab=lab)
    assert r.status == "ok" and old not in _ids(r.itinerary)


def test_move_puts_the_activity_on_the_chosen_day_or_says_why_not(engine, lab, brief, trip):
    act = trip.activities[0]
    days = movable_days(engine.cat, brief, trip, act.activity_id)
    assert days and act.day not in days
    moved = None
    for d in days:
        r = apply_day_edit(engine, brief, trip, DayEdit(op="move", activity_id=act.activity_id, to_date=d), today=TODAY, lab=lab)
        if r.status == "ok":
            moved = (d, r)
            break
    assert moved is not None, "no day accepted the move"
    d, r = moved
    assert next(a for a in r.itinerary.activities if a.activity_id == act.activity_id).day == d
    assert r.itinerary.proof.passed


def test_an_impossible_move_is_refused_in_plain_words(engine, lab, brief, trip):
    act = trip.activities[0]
    far = date(2027, 6, 30)  # long after the trip
    r = apply_day_edit(engine, brief, trip, DayEdit(op="move", activity_id=act.activity_id, to_date=far), today=TODAY, lab=lab)
    assert r.status != "ok" and r.note


def test_unknown_activity_is_refused(engine, lab, brief, trip):
    r = apply_day_edit(engine, brief, trip, DayEdit(op="lock", activity_id="NOPE-1"), today=TODAY, lab=lab)
    assert r.status != "ok" and r.note
