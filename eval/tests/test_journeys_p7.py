"""Phase 7 journeys J6-J10 against the running stack, offline (rules mode), through the gateway's /api/ws/* routes.

Run with the stack up:   scripts\\test-journeys.ps1     (starts it, runs J1-J10, stops it)
Without a gateway on 127.0.0.1:8080 every test here is skipped with that reason, never silently passed.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest

GATEWAY = "http://127.0.0.1:8080"
TODAY = "2027-05-20"  # the gateway's demo clock
J6_TEXT = "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian"
BASE = "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food, vegetarian"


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
    assert res.status_code == 200, f"{path} -> {res.status_code} {res.text[:300]}"
    return res.json()


def _turn(http, message, state=None):
    return _post(http, "/api/ws/turn", {"message": message, "state": state or {"today": TODAY}})


def _plan(http, brief):
    return _post(http, "/api/ws/plan", {"brief": brief, "today": TODAY})


def _bundle(http, brief, itinerary):
    return _post(http, "/api/ws/workspace", {"brief": brief, "itinerary": itinerary, "today": TODAY})


def _state(brief, plan, label="best_experience"):
    options = [o["itinerary"] for o in plan["options"]]
    chosen = next(i for i in options if i["label"] == label)
    return {"brief": brief, "itinerary": chosen, "options": options, "today": TODAY}


@pytest.fixture(scope="module")
def trip(http):
    t = _turn(http, BASE)
    assert t["kind"] == "plan" and t["agent"]["source"] == "rules"
    plan = _plan(http, t["brief"])
    assert plan["status"] == "ok" and plan["invalid"] == 0 and len(plan["options"]) >= 2
    return t["brief"], plan


# ---- J6 discover to plan ---------------------------------------------------------------------------------------------

def test_j6_discover_to_plan_to_day_by_day(http):
    r = _turn(http, J6_TEXT)
    assert r["kind"] == "discover" and len(r["ideas"]) >= 3
    for idea in r["ideas"]:
        assert idea["price_from"] <= r["brief"]["budget"] and idea["why"]
    idea = next((i for i in r["ideas"] if "FLR" in i["cities"]), r["ideas"][0])
    brief = {**r["brief"], "cities": [{"code": c, "must": True} for c in idea["cities"]],
             "nights": sum(idea["nights"].values())}
    plan = _plan(http, brief)
    assert plan["status"] == "ok" and len(plan["options"]) >= 2 and plan["invalid"] == 0
    assert [c["title"] for c in plan["comparison"]["cards"]][0] == "Smart saver"
    best = next(o["itinerary"] for o in plan["options"] if o["itinerary"]["label"] == "best_experience")
    wsb = _bundle(http, brief, best)
    days = wsb["dayplan"]["days"]
    assert wsb["validated"] and wsb["dayplan"]["violations"] == []
    meals = [b["title"] for d in days for b in d["blocks"] if b["kind"] == "meal"]
    assert meals and all("vegetarian" in m.lower() or "try" in m.lower() for m in meals)
    start = date.fromisoformat(days[0]["date"])
    for d in days:  # a museum is never scheduled on a day it is closed (synthetic and real closing days agree)
        for b in d["blocks"]:
            if b["kind"] == "activity" and b["source"] and "official" in b["source"]["name"]:
                assert date.fromisoformat(d["date"]).weekday() != 0, b["title"]
    assert (start - date.fromisoformat(TODAY)).days > 0


# ---- J7 edit by chat -------------------------------------------------------------------------------------------------------

def test_j7_edit_by_chat_shows_a_diff_and_stays_valid(http, trip):
    brief, plan = trip
    state = _state(brief, plan)
    r = _turn(http, "make day 4 lighter and add a cooking class in Florence", state)
    assert r["kind"] == "edit" and r["edit"]["status"] == "ok", r
    e = r["edit"]
    assert e["lines"] and e["kept"] >= 1 and e["checks_passed"] == e["checks_total"] == 12
    assert "Apply it?" in r["reply"]
    new = e["itinerary"]
    first = min(g["dep_local"][:10] for g in new["flights"])
    day4 = (date.fromisoformat(first) + timedelta(days=3)).isoformat()
    assert sum(1 for a in new["activities"] if a["day"] == day4) <= 1
    assert any(a["city"] == "FLR" and a["activity_id"].startswith("A-FLR") for a in new["activities"])
    wsb = _bundle(http, e["brief"], new)
    assert wsb["validated"] and wsb["costs"]["exact_total"] == new["total_cost"]


# ---- J8 no googling ------------------------------------------------------------------------------------------------------------

def test_j8_visa_and_packing_answers_come_from_sourced_facts(http, trip):
    brief, plan = trip
    r = _turn(http, "do we need a visa, and what should we pack?", _state(brief, plan))
    assert r["kind"] == "ask" and len(r["cards"]) >= 8
    visa = [c for c in r["cards"] if c["title"] in ("Visa needed", "Visa fee", "When to apply", "Passport validity")]
    assert len(visa) == 4 and all(c["source"]["url"].startswith("https://home-affairs.ec.europa.eu") for c in visa)
    pack = [c for c in r["cards"] if c not in visa and c["source"] is None or "scarf" in c["title"].lower() or "umbrella" in c["title"].lower() or "shoes" in c["title"].lower()]
    assert pack, "a packing list must be part of the answer"
    assert r["agent"]["source"] == "rules"


# ---- J9 agent quote ----------------------------------------------------------------------------------------------------------

def test_j9_agent_quote_hides_the_commission_from_the_client(http, trip):
    brief, plan = trip
    itn = next(o["itinerary"] for o in plan["options"] if o["itinerary"]["label"] == "best_experience")
    body = {"brief": brief, "itinerary": itn, "today": TODAY,
            "quote": {"agency_name": "Demo Travels", "client_name": "A. Client", "markup": {"kind": "percent", "value": 8}}}
    q = _post(http, "/api/ws/quote", body)
    agent, client = q["agent_view"], q["client_view"]
    assert agent["markup_amount"] == round(itn["total_cost"] * 0.08) and agent["commission"] > 0
    assert client["total"] == itn["total_cost"] + agent["commission"]
    assert not {"commission", "markup_amount", "net_cost"} & set(client), "the client view must not carry the commission"
    pdf = http.post("/api/ws/doc/quote", json=body)
    assert pdf.status_code == 200 and pdf.headers["content-type"].startswith("application/pdf") and pdf.content.startswith(b"%PDF")
    assert b"commission" not in pdf.content.lower() and b"Demo Travels" in pdf.content
    # the client opens the (simulated) approval link and approves: they only ever see the client view
    token = _post(http, "/api/ws/share", {"token": client["quote_no"], "payload": {"quote": client}})["token"]
    seen = http.get(f"/api/ws/shared/{token}").json()
    assert "commission" not in str(seen).lower() and seen["approved"] is False
    approved = _post(http, f"/api/ws/shared/{token}/approve", {})
    assert approved["approved"] is True and approved["approved_at"]


# ---- J10 money calendar ---------------------------------------------------------------------------------------------------------

def test_j10_earliest_deadline_is_right_and_cancelling_before_it_costs_nothing(http, trip):
    brief, plan = trip
    itn = next(o["itinerary"] for o in plan["options"] if o["itinerary"]["label"] == "cheapest")
    wsb = _bundle(http, brief, itn)
    cal = wsb["calendar"]
    stays = [e for e in cal["events"] if e["kind"] == "free_cancel_deadline" and e["label"].startswith("Hotel")]
    assert stays and cal["earliest_deadline"] == min(e["date"] for e in stays)
    reg = _post(http, "/api/ws/register", {"spec": wsb["spec"], "itineraries": [itn]})
    booking = http.get(f"/api/trips/{reg['options'][0]['booking_id']}").json()
    hotels = [i for i in booking["items"] if i["kind"] == "stay" and i["policy"]["free_until"]]
    earliest = min(hotels, key=lambda i: i["policy"]["free_until"])
    assert earliest["policy"]["free_until"] == cal["earliest_deadline"]
    assert date.fromisoformat(TODAY) <= date.fromisoformat(earliest["policy"]["free_until"])
    assert earliest["policy"]["penalty_now"] == 0, "before the deadline the penalty is zero"


# ---- J11 change one activity in the day plan --------------------------------------------------------------------------------------

def test_j11_swap_and_move_an_activity_from_the_day_plan_stays_valid(http, trip):
    brief, plan = trip
    itn = _state(brief, plan)["itinerary"]
    first = itn["activities"][0]
    opts = _post(http, "/api/ws/alternatives", {"brief": brief, "itinerary": itn, "activity_id": first["activity_id"], "today": TODAY})
    assert opts["alternatives"] and opts["days"]
    taken = {a["activity_id"] for a in itn["activities"]}
    assert all(a["activity_id"] not in taken for a in opts["alternatives"])

    swapped = None
    for alt in opts["alternatives"]:
        r = _post(http, "/api/ws/day-edit", {"brief": brief, "itinerary": itn, "today": TODAY,
                                              "edit": {"op": "swap", "activity_id": first["activity_id"], "to_activity_id": alt["activity_id"]}})
        if r["status"] == "ok":
            swapped = (alt, r)
            break
    assert swapped, "no alternative could be swapped in"
    alt, r = swapped
    ids = {a["activity_id"] for a in r["itinerary"]["activities"]}
    assert first["activity_id"] not in ids and alt["activity_id"] in ids
    assert r["checks_passed"] == r["checks_total"] == 12
    assert {f["flight_id"] for f in r["itinerary"]["flights"]} == {f["flight_id"] for f in itn["flights"]}  # nothing else moved
    assert first["activity_id"] in r["brief"]["avoid_activities"]
    assert _bundle(http, r["brief"], r["itinerary"])["validated"]

    moved = None
    for d in opts["days"]:
        m = _post(http, "/api/ws/day-edit", {"brief": brief, "itinerary": itn, "today": TODAY,
                                              "edit": {"op": "move", "activity_id": first["activity_id"], "to_date": d}})
        if m["status"] == "ok":
            moved = (d, m)
            break
    assert moved, "no day accepted the move"
    d, m = moved
    assert next(a for a in m["itinerary"]["activities"] if a["activity_id"] == first["activity_id"])["day"] == d

    refused = _post(http, "/api/ws/day-edit", {"brief": brief, "itinerary": itn, "today": TODAY,
                                                "edit": {"op": "move", "activity_id": first["activity_id"], "to_date": "2027-06-30"}})
    assert refused["status"] != "ok" and refused["note"]
