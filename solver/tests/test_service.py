"""HTTP contract of the solver service (what the Go gateway depends on)."""

import pytest
from fastapi.testclient import TestClient
from surely_solver.app import app, get_engine
from surely_solver.samples import make_spec


@pytest.fixture(scope="module")
def client(engine):
    app.dependency_overrides[get_engine] = lambda: engine
    yield TestClient(app)
    app.dependency_overrides.clear()


SPEC = make_spec(("PAR", "ROM"), nights=5)


def test_health_labels_the_inventory_synthetic(client):
    body = client.get("/health").json()
    assert body["inventory"]["synthetic"] is True and body["cpsat_smoke"]["status"] == "OPTIMAL"


def test_plan_returns_checked_options(client):
    resp = client.post("/plan", json={"spec": SPEC.model_dump(mode="json")}).json()
    assert resp["status"] == "ok" and resp["invalid"] == 0 and resp["synthetic"] is True
    assert all(all(c["passed"] for c in i["proof"]["checks"]) for i in resp["itineraries"])


def test_check_recomputes_a_proof_card(client):
    itn = client.post("/plan", json={"spec": SPEC.model_dump(mode="json")}).json()["itineraries"][0]
    card = client.post("/check", json={"spec": SPEC.model_dump(mode="json"), "itinerary": itn}).json()
    assert all(c["passed"] for c in card["checks"])
    itn["total_cost"] -= 1000
    bad = client.post("/check", json={"spec": SPEC.model_dump(mode="json"), "itinerary": itn}).json()
    assert not all(c["passed"] for c in bad["checks"])


def test_spec_validation_accepts_good_and_explains_bad_specs(client):
    good = client.post("/spec/validate", json=SPEC.model_dump(mode="json")).json()
    assert good["valid"] is True
    bad = client.post("/spec/validate", json={"adults": 0, "origin": "DEL"}).json()
    assert bad["valid"] is False and bad["errors"]


def test_recommendations_explain_themselves(client):
    ranked = client.post("/recommend", json={"interests": ["museums", "food"], "month": 6, "travellers": 2,
                                             "budget": 400000}).json()
    assert ranked and ranked[0]["reasons"] and ranked == sorted(ranked, key=lambda r: -r["score"])
    assert ranked[0]["city"] in {"PAR", "ROM", "FLR", "VIE", "AMS"}


def test_repair_over_http(client):
    itn = client.post("/plan", json={"spec": SPEC.model_dump(mode="json")}).json()["itineraries"][0]
    victim = itn["flights"][0]["flight_id"]
    body = {"spec": SPEC.model_dump(mode="json"), "itinerary": itn,
            "disruption": {"kind": "flight_cancelled", "flight_ids": [victim], "at": "2027-05-20"}}
    resp = client.post("/repair", json=body).json()
    assert resp["status"] == "ok" and resp["proposal"]["proof"]["checks"]
    assert victim not in [f["flight_id"] for f in resp["proposal"]["itinerary"]["flights"]]
