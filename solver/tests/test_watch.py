"""Trip Watch end to end against the mock TBO platform (in-process): book, fast-forward, detect,
fix through the supplier APIs, and keep the polling cheap."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from surely_tbosim.app import app as tbo_app

from surely_solver.app import get_engine
from surely_solver.watch.client import TBOClient
from surely_solver.watch.demo import setup_demo
from surely_solver.watch.engine import Watch
from surely_solver.watch.policy import PlatformRules, price_interval, status_interval
from surely_solver.watch.store import Store


@pytest.fixture()
def demo():
    w = Watch(get_engine, TBOClient(http=TestClient(tbo_app)), Store())
    out = setup_demo(w)
    return w, out["trip"]


def run_until(w, kind, days=200):
    for _ in range(days):
        got = [i for i in w.advance(1)["new_issues"] if i["kind"] == kind]
        if got:
            return got[0]
    raise AssertionError(f"no {kind} issue within {days} days")


def test_booking_goes_through_the_supplier_apis(demo):
    w, trip = demo
    kinds = {i["kind"] for i in trip["items"]}
    assert {"flight", "stay"} <= kinds
    assert all(i["booking_id"] for i in trip["items"])
    assert all(i.get("pnr") for i in trip["items"] if i["kind"] == "flight")
    assert any(i.get("connection") for i in trip["items"] if i["kind"] == "flight")


def test_price_drop_is_found_and_rebooked_for_less(demo):
    w, trip = demo
    w.set_rules(PlatformRules(auto_rebook_price_drops=False))  # ask the agent instead of rebooking automatically
    issue = run_until(w, "price_drop")
    assert issue["money"]["saving"] > 0 and issue["options"] == ["rebook", "dismiss"]
    done = w.approve(issue["id"])
    assert done["status"] == "approved" and done["money"]["captured"] > 0
    t = w.trip(trip["id"])
    assert any(e["kind"] == "saving" for e in t["ledger"])
    assert sum(done["money"]["split"].values()) == done["money"]["captured"]


def test_broken_connection_gets_a_proved_penalty_free_fix(demo):
    w, trip = demo
    w.set_rules(PlatformRules(auto_rebook_price_drops=True))
    issue = run_until(w, "connection_broken")
    assert issue["proposal"]["proof"]["passed"] is True
    assert issue["money"]["penalties"] == 0
    detected = datetime.fromisoformat(issue["detected_at"]).date().isoformat()
    assert detected <= "2027-04-05", "connection legs are polled every few days"
    w.approve(issue["id"])
    t = w.trip(trip["id"])
    assert sum(e["amount"] for e in t["ledger"] if e["kind"] == "penalty") == 0
    legs = [i for i in t["items"] if i["kind"] == "flight" and i["status"] == "active"]
    assert len(legs) == len(trip["itinerary"]["flights"])


def test_safe_retime_is_handled_without_bothering_anyone(demo):
    w, trip = demo
    w.set_rules(PlatformRules(auto_rebook_price_drops=True))
    issue = run_until(w, "schedule_change")
    assert issue["status"] == "auto_applied"
    assert any("now leaves at" in m["text"] for m in w.trip(trip["id"])["messages"])


def test_change_request_is_priced_and_proved(demo):
    w, trip = demo
    issue = w.change_request(trip["id"], "extend_city", "PAR")
    assert issue["proposal"]["proof"]["passed"] is True
    assert issue["money"]["extra_for_traveller"] == issue["money"]["penalties"] + issue["money"]["delta"]
    assert issue["needs"] in ("agent", "traveller")
    with pytest.raises(ValueError):
        w.change_request(trip["id"], "extend_city", "XXX")


def test_polling_is_much_cheaper_than_checking_daily(demo):
    w, _ = demo
    w.set_rules(PlatformRules(auto_rebook_price_drops=True))
    w.advance(120)
    m = w.meter()
    assert m["surely"]["calls"] < m["check_daily"]["calls"] / 2


def test_cadence_tightens_as_departure_nears():
    assert status_interval(170, False) > status_interval(60, False) > status_interval(20, False) > status_interval(5, False)
    assert status_interval(60, True) < status_interval(60, False)
    assert price_interval(-1) is None and price_interval(10) < price_interval(60)


def test_http_api_runs_the_demo_story():
    from fastapi import FastAPI

    from surely_solver.watch.routes import build_watch_router

    w = Watch(get_engine, TBOClient(http=TestClient(tbo_app)), Store())
    api = FastAPI()
    api.include_router(build_watch_router(get_engine, lambda: w))
    c = TestClient(api)
    trip = c.post("/ws/watch/demo").json()["trip"]
    adv = c.post("/ws/watch/advance", json={"days": 220, "stop_on_action": True}).json()
    opened = [i for i in adv["new_issues"] if i["status"] == "open" and i["needs"] == "agent"]
    assert opened, "fast-forward stops on the first day something needs an agent"
    assert any(i["status"] == "auto_applied" for i in adv["new_issues"]), "price drops and safe retimes need nobody"
    first = opened[-1]["id"]
    assert c.post(f"/ws/watch/issues/{first}/approve", json={"by": "agent"}).json()["status"] == "approved"
    assert c.post(f"/ws/watch/issues/{first}/approve", json={"by": "agent"}).status_code == 409
    assert c.get(f"/ws/watch/traveller/{trip['id']}").json()["credits"] > 0
    assert c.get(f"/ws/watch/trips/{trip['id']}/suggestions").json()["suggestions"]
    state = c.get("/ws/watch/state").json()
    assert state["trips"][0]["id"] == trip["id"] and state["simulated"] is True
    assert c.post("/ws/watch/trips/T-9999/change", json={"kind": "extend_city", "city": "PAR"}).status_code == 404
    # the clock stops once everyone is home
    for _ in range(12):
        c.post("/ws/watch/advance", json={"days": 220, "stop_on_action": False})
    assert c.get("/ws/watch/state").json()["summary"]["now"] < "2027-08-01"


def test_premium_upgrade_is_offered_proved_and_sold(demo):
    w, trip = demo
    issue = run_until(w, "upgrade_offer")
    assert issue["needs"] == "traveller" and issue["options"] == ["upgrade", "dismiss"]
    assert issue["proposal"]["proof"]["passed"] is True
    m = issue["money"]
    assert m["stars_to"] > m["stars_from"] and m["offered"] < m["published"]
    assert m["traveller_pays"] == m["extra"] + m["markup"]
    w.approve(issue["id"], decided_by="traveller")
    t = w.trip(trip["id"])
    assert any(i["ref"] == issue["proposal"]["hotel_id"] and i["status"] == "active" for i in t["items"])
    assert w.summary()["upsell_value"] > 0 and w.summary()["agent_markup"] == m["markup"]


def test_declined_upgrade_is_not_offered_again(demo):
    w, trip = demo
    issue = run_until(w, "upgrade_offer")
    w.dismiss(issue["id"])
    w.advance(20)
    again = [i for i in w.issues(trip["id"]) if i["kind"] == "upgrade_offer" and i["proposal"]["hotel_id"] == issue["proposal"]["hotel_id"]]
    assert len(again) == 1


def test_traveller_app_view_suggestions_and_questions(demo):
    from surely_solver.watch import concierge

    w, trip = demo
    v = concierge.traveller_view(w, trip["id"])
    assert v["next"]["kind"] == "flight" and "PNR" in v["next"]["detail"]
    assert len(v["days"]) == len({d["date"] for d in v["days"]})
    sugg = concierge.suggestions(w, trip["id"])
    assert sugg and len({s["activity_id"] for s in sugg}) == len(sugg)
    s0 = sugg[0]
    booked = concierge.add_activity(w, trip["id"], s0["activity_id"], s0["day"], s0["start"])
    assert booked["kind"] == "activity" and booked["booking_id"]
    assert any(a["activity_id"] == s0["activity_id"] for a in w.trip(trip["id"])["itinerary"]["activities"])
    assert "PNR" in concierge.ask(w, trip["id"], "When is my flight?")["answer"]
    assert concierge.ask(w, trip["id"], "Any vegetarian restaurant near the hotel?")["source"] == "agent"


def test_agency_book_risk_and_no_duplicate_alerts():
    from surely_solver.watch.book import seed_agency_book

    w = Watch(get_engine, TBOClient(http=TestClient(tbo_app)), Store())
    setup_demo(w)
    out = seed_agency_book(w, 6)
    assert len(out["booked"]) == 6
    w.advance(120)
    issues = w.issues()
    open_keys = [(i["trip_id"], i["item"], i["kind"]) for i in issues if i["status"] == "open" and i["kind"] != "deadline"]
    assert len(open_keys) == len(set(open_keys)), "a supplier change is raised once, not on every check"
    for t in w.trips():
        r = w.risk(t)
        assert 0 <= r["score"] <= 100 and r["reasons"]


@pytest.mark.parametrize("kind,expect", [
    ("flight_cancelled", "flight_cancelled"),
    ("connection_retime", "connection_broken"),
    ("reconfirmation_failed", "reconfirmation_failed"),
    ("hotel_overbooked", "supplier_cancelled"),
])
def test_chaos_button_breaks_a_live_booking_and_the_normal_path_fixes_it(demo, kind, expect):
    w, trip = demo
    out = w.break_trip(trip["id"], kind)
    kinds = [i["kind"] for i in out["issues"]]
    assert expect in kinds, (kind, kinds, out["item"])
    issue = next(i for i in out["issues"] if i["kind"] == expect)
    assert issue["status"] == "open" and issue["needs"] == "agent"
    if issue.get("proposal"):
        assert issue["proposal"]["proof"]["passed"] is True
    assert out["seconds"] < 30
    with pytest.raises(ValueError):
        w.break_trip(trip["id"], "meteor")


@pytest.mark.parametrize("key", ["iyer", "sharma", "khan", "reddy", "banerjee", "gill"])
def test_every_demo_books_and_scripts_its_year(key):
    """The demos around the world book on the mock TBO platform like the Mehra family's and get a scripted year."""
    from surely_solver.watch.demo import DEMOS

    w = Watch(get_engine, TBOClient(http=TestClient(tbo_app)), Store())
    out = setup_demo(w, key)
    assert out["demo"] == key and out["trip"]["name"] == DEMOS[key].name
    assert {s["city"] for s in out["trip"]["itinerary"]["stays"]} == set(DEMOS[key].cities)
    assert len(out["story"]) >= 3  # at least a price drop, a harmless retime and a failed reconfirmation
