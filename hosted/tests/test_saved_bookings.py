"""Bookings survive a serverless host: each request may land on a fresh instance with empty memory, so the browser keeps
the sealed booking and hands it back. These tests wipe the app's memory between steps to act out exactly that."""

import os
import tempfile

os.environ.setdefault("SURELY_STATE_DIR", tempfile.mkdtemp())
os.environ["LLM_PROVIDER"] = "mock"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from surely_hosted import app as hosted  # noqa: E402
from surely_hosted.bookings import Approvals, seal, shared_secret, unseal  # noqa: E402

c = TestClient(hosted.app)
REQUEST = "Paris and Rome, 6 nights, 2 adults, ₹3 lakh"


def new_instance() -> None:
    """A cold start: nothing this process remembered about bookings or proposals is left."""
    hosted.bookings.bookings.clear()
    hosted.proposals.clear()
    hosted.approvals.reset()


def approval(action: str, resource: str) -> str:
    return c.post("/api/approvals", json={"action": action, "resource": resource}).json()["approval_token"]


@pytest.fixture(scope="module")
def option():
    turn = c.post("/api/ws/turn", json={"message": REQUEST}).json()
    plan = c.post("/api/ws/plan", json={"brief": turn["brief"], "today": "2027-05-20"}).json()
    assert plan["status"] == "ok"
    reg = c.post("/api/ws/register", json={"spec": plan["spec"], "itineraries": [o["itinerary"] for o in plan["options"]]})
    assert reg.status_code == 200, reg.text
    opts = reg.json()["options"]
    for o in opts:  # kept so a test can register the same plan again on a cold instance
        o["_spec"], o["_its"] = plan["spec"], [x["itinerary"] for x in plan["options"]]
    return opts


def test_ids_are_random_and_every_option_comes_with_a_seal(option):
    ids = [o["booking_id"] for o in option]
    assert len(set(ids)) == len(ids) and all(i.startswith("BK-") and i != "BK-0001" for i in ids)
    # two cold instances registering the same plan must not hand out the same ids (a per-instance counter would)
    spec, its = option[0]["_spec"], option[0]["_its"]
    new_instance()
    again = [o["booking_id"] for o in c.post("/api/ws/register", json={"spec": spec, "itineraries": its}).json()["options"]]
    assert not set(again) & set(ids)
    assert all(unseal(o["seal"])["id"] == o["booking_id"] for o in option)


def test_a_booking_is_held_and_booked_across_cold_starts(option):
    bid, sealed = option[0]["booking_id"], option[0]["seal"]
    new_instance()
    assert c.get(f"/api/trips/{bid}").status_code == 404  # what happened before this fix
    restored = c.post("/api/trips/restore", json={"seal": sealed})
    assert restored.status_code == 200 and restored.json()["status"] == "quoted"

    new_instance()
    held = c.post(f"/api/trips/{bid}/hold", json={"approval_token": approval("hold_trip", bid), "idempotency_key": "h", "seal": sealed}).json()
    assert held["saga"]["status"] == "completed" and held["booking"]["status"] == "held" and held["booking"]["held_at"]

    new_instance()
    booked = c.post(f"/api/trips/{bid}/book", json={"approval_token": approval("book_trip", bid), "idempotency_key": "b",
                                                     "seal": held["booking"]["seal"]}).json()
    assert booked["booking"]["status"] == "confirmed" and booked["booking"]["booked_at"]
    assert all(i["voucher"].startswith("VCH-") for i in booked["booking"]["items"])

    new_instance()
    ans = c.post(f"/api/trips/{bid}/ask", json={"question": "What is the total?", "seal": booked["booking"]["seal"]}).json()
    assert ans["grounded"] is True


def test_an_older_copy_never_overwrites_a_newer_one(option):
    bid, old = option[1]["booking_id"], option[1]["seal"]
    new_instance()
    held = c.post(f"/api/trips/{bid}/hold", json={"approval_token": approval("hold_trip", bid), "seal": old}).json()["booking"]
    assert c.post("/api/trips/restore", json={"seal": old}).json()["status"] == "held"  # memory is newer: kept
    new_instance()
    c.post("/api/trips/restore", json={"seal": old})  # this instance only knew the quote
    assert c.post("/api/trips/restore", json={"seal": held["seal"]}).json()["status"] == "held"  # browser's is newer


def test_a_forged_or_mismatched_seal_is_refused(option):
    rec = unseal(option[2]["seal"])
    body, _, sig = option[2]["seal"].partition(".")
    assert c.post("/api/trips/restore", json={"seal": body + "." + "0" * len(sig)}).status_code == 400
    assert c.post("/api/trips/restore", json={"seal": "nonsense"}).status_code == 400
    other = option[0]["booking_id"]
    r = c.post(f"/api/trips/{other}/hold", json={"approval_token": approval("hold_trip", other), "seal": option[2]["seal"]})
    assert r.status_code == 400 and rec["id"] != other


def test_a_repair_proposal_survives_a_cold_start(option):
    bid = option[2]["booking_id"]
    new_instance()
    b = c.post(f"/api/trips/{bid}/hold", json={"approval_token": approval("hold_trip", bid), "seal": option[2]["seal"]}).json()["booking"]
    b = c.post(f"/api/trips/{bid}/book", json={"approval_token": approval("book_trip", bid), "seal": b["seal"]}).json()["booking"]
    stay = b["itinerary"]["stays"][-1]
    sim = c.post("/api/disruptions", json={"trip_id": bid, "seal": b["seal"], "disruption": {
        "kind": "city_closed", "city": stay["city"], "start": stay["check_in"], "end": stay["check_out"]}}).json()
    assert sim["status"] in ("ok", "infeasible"), sim  # an error from the solver fails the test
    if sim["status"] != "ok":
        pytest.skip(f"no repair exists for this trip: {sim.get('note')}")
    pid = sim["proposal_id"]
    new_instance()
    out = c.post(f"/api/repairs/{pid}/apply", json={"approval_token": approval("apply_repair", pid), "seal": b["seal"],
                                                    "proposal_seal": sim["proposal_seal"]}).json()
    assert out["saga"]["status"] == "completed", out
    assert all(s["city"] != stay["city"] for s in out["booking"]["itinerary"]["stays"])


def test_tokens_and_seals_verify_on_every_instance_of_a_deployment(monkeypatch):
    monkeypatch.delenv("APPROVAL_SECRET", raising=False)
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_test")
    a, shared = shared_secret()
    b, _ = shared_secret()
    assert shared and a == b
    tok, _ = Approvals(secret=a).issue("hold_trip", "BK-1", "advisor")
    assert Approvals(secret=b).verify(tok, "hold_trip", "BK-1") == "advisor"
    monkeypatch.setenv("APPROVAL_SECRET", "explicit")
    assert shared_secret() == (b"explicit", True)
    assert unseal(seal({"id": "BK-X"}))["id"] == "BK-X"
    assert c.get("/api/meta").json()["shared_state"] is hosted.SECRET_SHARED


def test_a_used_approval_cannot_be_replayed_on_a_cold_instance_with_a_later_seal(option):
    bid = option[1]["booking_id"]
    new_instance()
    quote = c.post("/api/trips/restore", json={"seal": option[1]["seal"]}).json()
    if quote["status"] != "quoted":
        pytest.skip("this option was already held by another test")
    tok = approval("hold_trip", bid)
    held = c.post(f"/api/trips/{bid}/hold", json={"approval_token": tok, "seal": option[1]["seal"]}).json()["booking"]
    new_instance()
    r = c.post(f"/api/trips/{bid}/hold", json={"approval_token": tok, "seal": held["seal"]})
    assert r.status_code == 403 and "already used" in r.json()["detail"]


def test_two_copies_at_the_same_revision_settle_on_the_same_one_everywhere():
    from surely_hosted.bookings import Bookings
    a = {"id": "BK-TIE00001", "items": [], "rev": 3, "updated_at": "2027-05-20T10:00:00+00:00", "status": "held"}
    b = dict(a, updated_at="2027-05-20T10:00:05+00:00", status="confirmed")
    one, two = Bookings(), Bookings()
    one.restore(seal(a)); one.restore(seal(b))
    two.restore(seal(b)); two.restore(seal(a))
    assert one.get(a["id"])["status"] == two.get(a["id"])["status"] == "confirmed"


def test_every_unexpired_approval_stays_spent_however_many_were_used():
    """A token is kept in the booking until it expires, not until 32 newer ones push it out (review finding)."""
    import time

    from surely_hosted.bookings import ApprovalRequired, Bookings
    bid = "BK-SPENT001"
    one = Bookings()
    one.restore(seal({"id": bid, "items": [], "rev": 1, "updated_at": "2027-05-20T10:00:00+00:00", "status": "confirmed"}))
    one.mark_spent(bid, {"n": "long-gone", "exp": int(time.time()) - 5})  # an expired approval needs no remembering
    ap = Approvals()
    toks = [ap.issue("apply_repair", bid, "t")[0] for _ in range(40)]
    for t in toks:
        one.mark_spent(bid, ap.check(t, "apply_repair", bid))
    carried = unseal(one.get(bid)["seal"])["spent"]
    assert len(carried) == 40 and "long-gone" not in str(carried)
    cold = Approvals()
    cold.seed(carried)
    with pytest.raises(ApprovalRequired, match="already used"):
        cold.check(toks[0], "apply_repair", bid)


def test_spent_approvals_from_older_seals_are_still_honoured():
    """Seals saved by the previous build carry bare nonces; they still count as spent."""
    ap = Approvals()
    tok = ap.issue("hold_trip", "BK-OLDSEAL1", "t")[0]
    n = ap.check(tok, "hold_trip", "BK-OLDSEAL1")["n"]
    cold = Approvals()
    cold.seed([n])
    from surely_hosted.bookings import ApprovalRequired
    with pytest.raises(ApprovalRequired, match="already used"):
        cold.check(tok, "hold_trip", "BK-OLDSEAL1")
