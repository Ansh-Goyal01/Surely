"""The hosted app end to end, the way the web app uses it on Vercel: plan, register, hold and book with approvals,
repair a disruption, run Trip Watch with the in-process mock TBO platform, and break a live booking."""

import os
import tempfile

os.environ["SURELY_STATE_DIR"] = tempfile.mkdtemp()
os.environ["LLM_PROVIDER"] = "mock"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from surely_hosted.app import app  # noqa: E402

c = TestClient(app)
REQUEST = "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food"


def approval(action: str, resource: str) -> str:
    r = c.post("/api/approvals", json={"action": action, "resource": resource})
    assert r.status_code == 200
    return r.json()["approval_token"]


def test_meta_cities_reports():
    hello = c.get("/api/hello").json()  # same shape as the gateway's, which the web app's status chain reads
    assert hello["status"] == "ok" and hello["solver"]["status"] == "ok" and hello["solver"]["cpsat_smoke"]["status"]
    m = c.get("/api/meta").json()
    assert m["synthetic"] is True and m["agent"]["live"] is False and m["today"]
    assert any(x["code"] == "ROM" for x in c.get("/api/cities").json())
    assert c.get("/api/reports/watch_sim.json").json()["trips_booked"] == 60
    assert c.get("/api/reports/../pyproject.toml").status_code == 404


@pytest.fixture(scope="module")
def planned():
    turn = c.post("/api/ws/turn", json={"message": REQUEST}).json()
    assert turn["agent"]["source"] == "rules"
    plan = c.post("/api/ws/plan", json={"brief": turn["brief"], "today": "2027-05-20"}).json()
    assert plan["status"] == "ok" and len(plan["options"]) == 3
    reg = c.post("/api/ws/register", json={"spec": plan["spec"], "itineraries": [o["itinerary"] for o in plan["options"]]})
    assert reg.status_code == 200, reg.text
    return plan, reg.json()["options"]


def test_booking_needs_one_use_approvals(planned):
    _, opts = planned
    bid = opts[0]["booking_id"]
    assert opts[0]["checks_passed"] == opts[0]["checks_total"]
    assert c.post(f"/api/trips/{bid}/hold", json={"approval_token": ""}).status_code == 403
    tok = approval("hold_trip", bid)
    held = c.post(f"/api/trips/{bid}/hold", json={"approval_token": tok, "idempotency_key": "k1"}).json()
    assert held["saga"]["status"] == "completed" and held["booking"]["status"] == "held"
    again = c.post(f"/api/trips/{bid}/hold", json={"approval_token": tok, "idempotency_key": "k1"})
    assert again.status_code == 403 and "already used" in again.json()["detail"]
    wrong = c.post(f"/api/trips/{bid}/book", json={"approval_token": approval("book_trip", "BK-9999")})
    assert wrong.status_code == 403
    booked = c.post(f"/api/trips/{bid}/book", json={"approval_token": approval("book_trip", bid), "idempotency_key": "k2"}).json()
    assert booked["booking"]["status"] == "confirmed"
    assert all(i["voucher"].startswith("VCH-") for i in booked["booking"]["items"])
    assert any(i.get("policy") for i in booked["booking"]["items"])
    ans = c.post(f"/api/trips/{bid}/ask", json={"question": "Can I still cancel the hotel?"}).json()
    assert ans["grounded"] is True


def test_disruption_repair_is_applied_with_an_approval(planned):
    _, opts = planned
    bid = opts[1]["booking_id"]
    c.post(f"/api/trips/{bid}/hold", json={"approval_token": approval("hold_trip", bid)})
    c.post(f"/api/trips/{bid}/book", json={"approval_token": approval("book_trip", bid)})
    stay = opts[1]["itinerary"]["stays"][1]
    city = stay["city"]
    sim = c.post("/api/disruptions", json={"trip_id": bid, "disruption": {
        "kind": "city_closed", "city": city, "start": stay["check_in"], "end": stay["check_out"]}}).json()
    assert sim["status"] == "ok" and sim["proposal_id"], sim
    pid = sim["proposal_id"]
    out = c.post(f"/api/repairs/{pid}/apply", json={"approval_token": approval("apply_repair", pid)}).json()
    assert out["saga"]["status"] == "completed"
    assert all(s["city"] != city for s in out["booking"]["itinerary"]["stays"])


def test_trip_watch_runs_in_process_and_a_person_can_break_a_trip():
    assert c.get("/api/ws/watch/health").json()["tbo"] == "ok"
    demo = c.post("/api/ws/watch/demo").json()
    tid = demo["trip"]["id"]
    st = c.get("/api/ws/watch/state").json()
    assert st["summary"]["trips"] == 1
    out = c.post(f"/api/ws/watch/trips/{tid}/break", json={"kind": "flight_cancelled"}).json()
    assert out["issues"] and out["issues"][0]["kind"] == "flight_cancelled"
    adv = c.post("/api/ws/watch/advance", json={"days": 30, "stop_on_action": False})
    assert adv.status_code == 200
    assert c.get(f"/api/ws/watch/traveller/{tid}").json()["id"] == tid


def test_share_links_and_quote_approval():
    tok = c.post("/api/ws/share", json={"payload": {"x": 1}}).json()["token"]
    assert c.get(f"/api/ws/shared/{tok}").json()["payload"] == {"x": 1}
    assert c.post(f"/api/ws/shared/{tok}/approve").json()["approved"] is True
    assert c.get("/api/ws/shared/nope").status_code == 404
