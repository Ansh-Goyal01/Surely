"""The TBO contract: the whole post-booking journey runs against the mock, every supplier call is recorded, and the
calls must match `surely_solver.watch.contract.CONTRACT` exactly. If Surely starts calling a new TBO method, sends a
new field or reads a field the mock does not return, this test fails until the contract (and docs/TBO_INTEGRATION.md)
says so. That keeps the list of fields to map for TBO's live APIs complete."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from surely_tbosim.app import app as tbo_app

from surely_solver.app import get_engine
from surely_solver.watch import concierge
from surely_solver.watch.client import TBOClient
from surely_solver.watch.contract import CONTRACT, resolve
from surely_solver.watch.demo import setup_demo
from surely_solver.watch.engine import Watch
from surely_solver.watch.policy import PlatformRules
from surely_solver.watch.store import Store

DOC = Path(__file__).resolve().parents[2] / "docs" / "TBO_INTEGRATION.md"


class Recorder(TestClient):
    """A TestClient over the mock that keeps every supplier request and response."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.log: list[tuple[str, dict, dict]] = []

    def post(self, url, *args, **kwargs):  # noqa: ANN001, ANN201 - same signature as httpx
        r = super().post(url, *args, **kwargs)
        path = str(url)
        if not path.startswith("/sim/") and r.status_code < 400:
            self.log.append((path, kwargs.get("json") or {}, r.json()))
        return r


def sent_paths(body, prefix: str = "") -> set[str]:
    out: set[str] = set()
    for k, v in body.items():
        key = f"{prefix}{k}"
        if isinstance(v, list) and v and isinstance(v[0], dict):
            for item in v:
                out |= sent_paths(item, f"{key}[].")
        else:
            out.add(key)
    return out


@pytest.fixture(scope="module")
def journey():
    http = Recorder(tbo_app)
    w = Watch(get_engine, TBOClient(http=http), Store())
    trip = setup_demo(w)["trip"]
    w.set_rules(PlatformRules(auto_rebook_price_drops=True))
    w.advance(60)  # price checks, rebooks, retimes
    for issue in w.issues(trip["id"]):
        if issue["status"] == "open" and issue["kind"] == "upgrade_offer":
            try:
                w.approve(issue["id"], decided_by="traveller")  # PreBook, Book, Cancel on a new hotel
            except ValueError:
                pass
            break
    ideas = concierge.suggestions(w, trip["id"])
    if ideas:  # the traveller app's one-tap booking: Sightseeing Book
        s = ideas[0]
        concierge.add_activity(w, trip["id"], s["activity_id"], s["day"], s["start"], "traveller")
    out = w.break_trip(trip["id"], "flight_cancelled")  # GetBookingDetails, then a fix
    fix = next((i for i in out["issues"] if i.get("proposal")), None)
    if fix:
        w.approve(fix["id"])  # SendChangeRequest, GetChangeRequest, re-booking
    return http.log


def test_every_supplier_call_is_in_the_contract(journey):
    called = {path for path, _, _ in journey}
    unknown = called - CONTRACT.keys()
    assert not unknown, f"Surely calls TBO methods the contract does not list: {sorted(unknown)}"
    assert len(called) >= 12, f"the journey should exercise most of the contract, got {sorted(called)}"


def test_every_field_sent_is_in_the_contract(journey):
    for path, body, _ in journey:
        extra = sent_paths(body) - set(CONTRACT[path]["sends"])
        assert not extra, f"{path} sends fields the contract does not list: {sorted(extra)}"


def test_every_field_read_is_returned(journey):
    by_path: dict[str, list[dict]] = {}
    for path, _, resp in journey:
        by_path.setdefault(path, []).append(resp)
    for path, responses in by_path.items():
        for field in CONTRACT[path]["reads"]:
            if field.endswith("PublishedFare"):
                continue  # only present on rooms on deal; Surely falls back to TotalFare
            assert any(resolve(r, field) for r in responses), f"{path}: no response had {field}"


def test_the_integration_doc_lists_every_method():
    text = DOC.read_text(encoding="utf-8")
    for path, c in CONTRACT.items():
        assert f"`{path}`" in text, f"docs/TBO_INTEGRATION.md does not mention {path}"
        assert c["tbo"] in text
