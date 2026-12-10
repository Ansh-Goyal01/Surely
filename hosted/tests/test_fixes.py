"""When a request or a change has no valid trip, Surely says why in plain words and offers fixes that work.

Covers the changes people make in the planner: dates past the inventory window, one city for many nights, a city
with no same-day flight home, and the chat edits (dates, cities, nights, travellers, budget, hotels)."""

import copy
import os
import tempfile

os.environ.setdefault("SURELY_STATE_DIR", tempfile.mkdtemp())
os.environ.setdefault("LLM_PROVIDER", "mock")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from surely_hosted.app import app  # noqa: E402

c = TestClient(app)
TODAY = "2027-05-20"


def brief_for(text: str) -> dict:
    return c.post("/api/ws/turn", json={"message": text}).json()["brief"]


def plan(brief: dict) -> dict:
    return c.post("/api/ws/plan", json={"brief": brief, "today": TODAY}).json()


@pytest.fixture(scope="module")
def trip():
    b = brief_for("Paris and Rome, 6 nights, 2 adults, ₹3 lakh")
    p = plan(b)
    assert p["status"] == "ok"
    return b, p["options"][-1]["itinerary"]


def edit(trip, **change) -> dict:
    b, itn = trip
    nb = copy.deepcopy(b) | change
    return c.post("/api/ws/edit", json={"brief": nb, "itinerary": itn, "today": TODAY}).json()


def test_dates_past_the_inventory_window_are_explained_with_a_working_fix(trip):
    out = edit(trip, depart="2027-06-27")
    assert out["status"] == "infeasible"
    assert "30 June 2027" in out["note"] and "3 July 2027" in out["note"]
    fix = next(f for f in out["fixes"] if f["label"].startswith("Leave on"))
    assert fix["patch"]["depart"] == "2027-06-24"
    assert edit(trip, **fix["patch"])["status"] == "ok"


def test_one_city_can_hold_more_than_five_nights(trip):
    assert edit(trip, cities=[{"code": "PAR", "must": True}])["status"] == "ok"
    assert plan(brief_for("Paris, 8 nights, 2 adults, ₹3 lakh"))["status"] == "ok"


def test_a_city_with_no_same_day_flight_home_gets_a_stop_added():
    b = brief_for("New York, 5 nights, 2 adults, ₹5 lakh")
    p = plan(b)
    assert p["status"] != "ok" and "same day" in p["reason"]
    fix = next(f for f in p["fixes"] if f["label"].startswith("Add "))
    assert plan(b | fix["patch"])["status"] == "ok"


@pytest.mark.parametrize("change", [
    {"depart": "2027-06-15"}, {"depart": "2027-06-20"}, {"nights": 8}, {"nights": 4}, {"adults": 3},
    {"budget": 400000}, {"min_stars": 4}, {"flex_days": 2},
    {"cities": [{"code": "PAR", "must": True}, {"code": "ROM", "must": True}, {"code": "BCN", "must": True}]},
    {"cities": [{"code": "LON", "must": True}, {"code": "PAR", "must": True}]},
])
def test_everyday_changes_apply(trip, change):
    out = edit(trip, **change)
    assert out["status"] == "ok", (change, out.get("note"))
    assert out["checks_passed"] == out["checks_total"]


@pytest.mark.parametrize("message", ["move the trip to 15 June", "make it 8 nights", "add Barcelona",
                                     "swap Rome for Barcelona", "make day 4 lighter", "budget 4 lakh"])
def test_chat_changes_are_understood_and_proved(trip, message):
    b, itn = trip
    r = c.post("/api/ws/turn", json={"message": message, "state": {"brief": b, "itinerary": itn, "options": [itn], "today": TODAY}}).json()
    assert r["kind"] == "edit" and r["edit"]["status"] == "ok", (message, r["reply"])


def test_a_chat_change_that_cannot_work_offers_tappable_fixes(trip):
    b, itn = trip
    r = c.post("/api/ws/turn", json={"message": "move the trip to 28 June", "state": {"brief": b, "itinerary": itn, "options": [itn], "today": TODAY}}).json()
    assert r["edit"]["status"] == "infeasible" and "30 June 2027" in r["reply"]
    assert any("patch" in chip for chip in r["chips"])
