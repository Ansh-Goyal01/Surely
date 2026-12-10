"""Phase 7 P1 backend: calendar export, WhatsApp text, agent quote (commission stays private), and the PDFs."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from surely_solver.app import app
from surely_solver.product import documents, share
from surely_solver.product.brief import Brief, BriefCity
from surely_solver.product.costs import breakdown
from surely_solver.product.dayplan import build_day_plan
from surely_solver.product.labels import Labeler
from surely_solver.product.workspace import plan_workspace

TODAY = date(2027, 5, 20)
FIXED = {"flight", "transfer", "checkin", "checkout", "activity"}


@pytest.fixture(scope="module")
def lab(engine):
    return Labeler(engine.cat)


@pytest.fixture(scope="module")
def brief():
    return Brief(adults=2, nights=10, cities=[BriefCity(code=c) for c in ("ROM", "FLR", "BCN")], budget=400_000,
                 interests=["museums", "food"], food=["vegetarian"])


@pytest.fixture(scope="module")
def itn(engine, lab, brief):
    wp = plan_workspace(engine, lab, brief, today=TODAY)
    return next(o.itinerary for o in wp.options if o.itinerary.label == "best_experience")


@pytest.fixture(scope="module")
def plan(itn, brief, engine, lab):
    return build_day_plan(itn, brief, engine.cat, lab, today=TODAY)


def test_ics_has_every_flight_checkin_and_activity_with_valid_lines(itn, plan, engine):
    text = share.to_ics(itn, plan, engine.cat, name="Trip", now=datetime(2027, 5, 20, tzinfo=timezone.utc))
    expected = sum(1 for d in plan.days for b in d.blocks if b.kind in FIXED)
    assert text.count("BEGIN:VEVENT") == text.count("END:VEVENT") == expected > 15
    assert text.startswith("BEGIN:VCALENDAR") and text.rstrip().endswith("END:VCALENDAR")
    for line in text.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line
    starts = re.findall(r"DTSTART:(\d{8}T\d{6}Z)", text)
    assert len(starts) == expected
    first_flight = min(itn.flights, key=lambda g: g.dep_local)
    assert text.count("SUMMARY:Flight") == len(itn.flights) and first_flight.origin == "DEL"


def test_whatsapp_text_names_the_route_every_day_and_the_simulation(itn, brief, plan, engine, lab):
    costs = breakdown(itn, brief, engine.cat, lab)
    msg = share.whatsapp_text(itn, brief, plan, engine.cat, costs)
    assert "SIMULATED" in msg and all(d.title in msg for d in plan.days)


def test_quote_total_is_net_plus_markup_and_lines_add_up(itn, brief):
    r = share.build_quote(itn, brief, share.QuoteInput(markup=share.Markup(kind="percent", value=8), service_fee=2000, client_name="A. Client"), TODAY)
    a, c = r.agent_view, r.client_view
    assert a.net_cost == itn.total_cost and a.markup_amount == round(itn.total_cost * 0.08)
    assert a.commission == a.markup_amount + 2000 and a.client_total == itn.total_cost + a.commission == c.total
    assert sum(line.amount for line in c.lines) == c.total
    fixed = share.build_quote(itn, brief, share.QuoteInput(markup=share.Markup(kind="fixed", value=15000)), TODAY)
    assert fixed.agent_view.markup_amount == 15000


def test_j9_the_client_view_and_the_quote_pdf_never_reveal_the_commission(itn, brief, plan, engine, lab):
    r = share.build_quote(itn, brief, share.QuoteInput(markup=share.Markup(kind="percent", value=8), agency_name="Demo Travels", client_name="A. Client"), TODAY)
    client_json = json.dumps(r.client_view.model_dump(mode="json")).lower()
    for secret in ("commission", "markup", "net_cost", "margin"):
        assert secret not in client_json
    pdf = documents.quote_pdf(r, itn, brief, plan, lab)
    low = pdf.lower()
    assert pdf.startswith(b"%PDF") and b"demo travels" in low and r.client_view.quote_no.encode().lower() in low
    assert b"commission" not in low and b"markup" not in low
    assert documents.inr(r.agent_view.net_cost).encode() not in pdf, "the net cost must not appear in the client's PDF"
    assert documents.inr(r.client_view.total).encode() in pdf


def test_documents_are_valid_pdfs_and_say_what_they_are(itn, brief, plan, engine, lab):
    costs = breakdown(itn, brief, engine.cat, lab)
    it = documents.itinerary_pdf(itn, brief, plan, costs, lab, TODAY)
    assert it.startswith(b"%PDF") and b"SIMULATED" in it
    visa = documents.visa_support_pdf(itn, brief, plan, engine.cat, lab, None, TODAY)
    assert b"PROVISIONAL" in visa and b"not booked" in visa and b"consulate" in visa  # PDF escapes the parentheses
    wallet = documents.wallet_pdf(itn, brief, engine.cat, lab, {"id": "BK-0001", "items": []})
    assert wallet.count(b"QR PLACEHOLDER") >= len(itn.flights) and b"PROVISIONAL" in wallet
    booking = {"id": "BK-0002", "items": [{"id": g.flight_id, "status": "confirmed", "voucher": "VCH-123"} for g in itn.flights]}
    confirmed = documents.visa_support_pdf(itn, brief, plan, engine.cat, lab, booking, TODAY)
    assert b"CONFIRMED, ref VCH-123" in confirmed


def test_routes_return_pdf_ics_and_quote(itn, brief):
    body = {"brief": brief.model_dump(mode="json"), "itinerary": itn.model_dump(mode="json"), "today": TODAY.isoformat()}
    with TestClient(app) as client:
        for path, mime in (("/ws/doc/itinerary", "application/pdf"), ("/ws/doc/visa", "application/pdf"), ("/ws/share/ics", "text/calendar")):
            r = client.post(path, json=body)
            assert r.status_code == 200 and r.headers["content-type"].startswith(mime), path
        q = client.post("/ws/quote", json={**body, "quote": {"markup": {"kind": "percent", "value": 8}}})
        assert q.status_code == 200 and q.json()["agent_view"]["commission"] > 0
        pdf = client.post("/ws/doc/quote", json={**body, "quote": {"markup": {"kind": "percent", "value": 8}}})
        assert pdf.content.startswith(b"%PDF") and b"commission" not in pdf.content.lower()
        bad = client.post("/ws/doc/itinerary", json={**body, "brief": {**body["brief"], "budget": 1000}})
        assert bad.status_code == 409  # a trip that no longer passes the checker is refused
