"""Every city card and ready-made trip on Explore asks the planner something it can answer: each request in
web/src/views/places.ts returns at least one valid trip from the inventory."""

import os
import re
import tempfile
from pathlib import Path

os.environ.setdefault("SURELY_STATE_DIR", tempfile.mkdtemp())
os.environ.setdefault("LLM_PROVIDER", "mock")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from surely_hosted.app import app  # noqa: E402

PLACES = (Path(__file__).resolve().parents[2] / "web" / "src" / "views" / "places.ts").read_text(encoding="utf-8")
REQUESTS = sorted(set(re.findall(r'"([^"]+, \d+ nights, \d+ adults, ₹[\d.]+ lakh[^"]*)"', PLACES)))
c = TestClient(app)


def test_the_page_has_its_cities_and_trips():
    assert len(REQUESTS) >= 35


@pytest.mark.parametrize("request_text", REQUESTS)
def test_every_explore_request_plans(request_text):
    turn = c.post("/api/ws/turn", json={"message": request_text}).json()
    assert turn.get("brief"), turn
    plan = c.post("/api/ws/plan", json={"brief": turn["brief"], "today": "2027-05-20"}).json()
    assert plan["status"] == "ok" and plan["options"], (request_text, plan.get("status"))
