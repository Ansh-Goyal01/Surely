"""The five demo journeys (J1-J5) against the running stack, offline, with the mock LLM.

Run with the stack up:   scripts\\test-journeys.ps1     (starts it, runs this file, stops it)
Without a gateway on 127.0.0.1:8080 every test here is skipped with that reason, never silently passed.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest

GATEWAY = "http://127.0.0.1:8080"
J1_TEXT = "4 cities in Europe, 10 nights, 2 adults, ₹4 lakh, love museums, flexible by 2 days"
J2_BASE = "Paris, Rome and Barcelona for 9 nights, 2 adults, budget ₹5 lakh, flexible by 2 days, love museums"
# The spec's wording swaps in Amsterdam, but the synthetic inventory has cooking classes only in BCN, DPS, FLR and KYO
# (docs/DECISIONS.md D-019), so the demo swaps in Florence. The Amsterdam wording is tested as a proven-infeasible case.
J2_CHANGE = "swap Barcelona for Florence and add a cooking class"
J2_AS_WRITTEN = "swap Barcelona for Amsterdam and add a cooking class"


@pytest.fixture(scope="module")
def http():
    client = httpx.Client(base_url=GATEWAY, timeout=240)
    try:
        client.get("/healthz").raise_for_status()
    except httpx.HTTPError:
        pytest.skip("gateway not running on 127.0.0.1:8080 (start it with scripts\\dev.ps1)")
    client.post("/api/demo/reset")
    yield client
    client.close()


def _post(http: httpx.Client, path: str, body: dict) -> dict:
    res = http.post(path, json=body)
    assert res.status_code == 200, f"{path} -> {res.status_code} {res.text}"
    return res.json()


def _token(http: httpx.Client, action: str, resource: str) -> str:
    return _post(http, "/api/approvals", {"action": action, "resource": resource, "approver": "advisor"})["approval_token"]


@pytest.fixture(scope="module")
def j2(http):
    draft = _post(http, "/api/intake", {"text": J2_BASE})
    assert draft["ready"], draft
    return draft, _post(http, "/api/intake/refine", {"draft": draft, "text": J2_CHANGE})


def test_j1_plan_returns_three_options_each_passing_every_check(http):
    draft = _post(http, "/api/intake", {"text": J1_TEXT})
    assert draft["ready"] and draft["source"] == "mock"
    assert draft["understood"], "the advisor must be shown what was understood"

    plan = _post(http, "/api/plan", {"spec": draft["spec"]})

    assert plan["status"] == "ok" and plan["invalid"] == 0
    # "Up to 3 diverse options": modes that converge on the same itinerary are merged, and the time-limited solve
    # makes how many survive vary between runs (observed 2 to 3). The cheapest is always offered.
    labels = {o["label"] for o in plan["options"]}
    assert "cheapest" in labels and labels <= {"cheapest", "best_experience", "most_flexible"} and len(labels) >= 2
    for option in plan["options"]:
        assert option["checks_total"] >= 12 and option["checks_passed"] == option["checks_total"]


def test_j2_refine_swaps_a_city_and_still_plans(http, j2):
    before, after = j2

    assert "BCN" in before["fields"]["cities"]
    assert "BCN" not in after["fields"]["cities"] and "FLR" in after["fields"]["cities"]
    assert after["ready"], after
    plan = _post(http, "/api/plan", {"spec": after["spec"]})
    assert plan["status"] == "ok", plan.get("note")


def test_j2_as_written_is_declared_infeasible_with_measured_relaxations(http, j2):
    amsterdam = _post(http, "/api/intake/refine", {"draft": j2[0], "text": J2_AS_WRITTEN})

    plan = _post(http, "/api/plan", {"spec": amsterdam["spec"]})

    assert plan["status"] == "infeasible", "no cooking class exists in Amsterdam, so no valid trip may be returned"
    assert plan["options"] == [] and plan["relaxations"], "an infeasible answer must come with ranked relaxations"


@pytest.fixture(scope="module")
def booked(http, j2):
    """J3 set-up: the cheapest refined option, held and booked by a human-approved saga."""
    plan = _post(http, "/api/plan", {"spec": j2[1]["spec"]})
    option = next(o for o in plan["options"] if o["label"] == "cheapest")
    bid = option["booking_id"]
    hold = _post(http, f"/api/trips/{bid}/hold", {"approval_token": _token(http, "hold_trip", bid), "idempotency_key": "j3-hold"})
    assert hold["saga"]["status"] == "completed"
    book = _post(http, f"/api/trips/{bid}/book", {"approval_token": _token(http, "book_trip", bid), "idempotency_key": "j3-book"})
    assert book["saga"]["status"] == "completed"
    return book["booking"]


def test_j3_disruption_is_guarded_repaired_approved_and_never_double_booked(http, booked):
    paris = next(s for s in booked["itinerary"]["stays"] if s["city"] == "PAR")
    last_night = date.fromisoformat(paris["check_out"]) - timedelta(days=1)
    closed = {"kind": "city_closed", "city": "PAR", "start": paris["check_in"], "end": last_night.isoformat()}

    sim = _post(http, "/api/disruptions", {"trip_id": booked["id"], "disruption": closed})

    assert sim["status"] == "ok" and sim["alert"]["affected_items"], sim
    assert sim["proposal"]["proof"]["checks"] and all(c["passed"] for c in sim["proposal"]["proof"]["checks"])
    closed_nights = {date.fromisoformat(paris["check_in"]) + timedelta(days=i) for i in range((last_night - date.fromisoformat(paris["check_in"])).days + 1)}
    for stay in sim["proposal"]["itinerary"]["stays"]:
        nights = {date.fromisoformat(stay["check_in"]) + timedelta(days=i) for i in range((date.fromisoformat(stay["check_out"]) - date.fromisoformat(stay["check_in"])).days)}
        assert not (stay["city"] == "PAR" and nights & closed_nights), "no night may be spent in the closed city"

    pid = sim["proposal_id"]
    first = _post(http, f"/api/repairs/{pid}/apply", {"approval_token": _token(http, "apply_repair", pid), "idempotency_key": "j3-apply"})
    assert first["saga"]["status"] == "completed"
    confirmed = [i for i in first["booking"]["items"] if i["status"] == "confirmed"]
    assert confirmed and all(i.get("voucher") for i in confirmed), "new vouchers on every confirmed item"

    retry = http.post(f"/api/repairs/{pid}/apply", json={"approval_token": _token(http, "apply_repair", pid), "idempotency_key": "j3-apply"})
    assert retry.status_code in (200, 409), retry.text
    after = http.get(f"/api/trips/{booked['id']}").json()
    assert sorted(i["id"] for i in after["items"] if i["status"] == "confirmed") == sorted(i["id"] for i in confirmed), "a retry must not double-book"


def test_j4_action_tools_are_refused_without_a_valid_approval_token(http, booked):
    res = http.post("/api/repairs/RP-9999/apply", json={"idempotency_key": "x"})
    assert res.status_code == 403 and res.json()["error"] == "approval_required"

    wrong = _token(http, "hold_trip", "some-other-resource")
    res = http.post(f"/api/trips/{booked['id']}/cancel", json={"approval_token": wrong, "item_id": booked["items"][0]["id"], "idempotency_key": "x"})
    assert res.status_code == 403 and res.json()["error"] == "approval_required"


def test_j5_service_question_is_answered_from_the_booking_only(http, booked):
    answer = _post(http, f"/api/trips/{booked['id']}/ask", {"question": "what's my hotel's cancellation deadline in Rome?"})
    assert answer["grounded"] and answer["text"]

    unknown = _post(http, f"/api/trips/{booked['id']}/ask", {"question": "what is the wifi password at the hotel?"})
    assert unknown["grounded"] is False and "not in the booking" in unknown["text"].lower()
