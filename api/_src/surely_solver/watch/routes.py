"""HTTP API for Trip Watch, mounted on the solver service under /ws/watch/* (the gateway forwards
/api/ws/* there, so the web app reaches it at /api/ws/watch/*)."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import lru_cache
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from surely_models import Itinerary, TripSpec

from surely_solver.engine import Engine
from surely_solver.watch.client import SupplierError, TBOClient
from surely_solver.watch import concierge
from surely_solver.watch.book import seed_agency_book
from surely_solver.watch.demo import DEMOS, list_demos, setup_demo
from surely_solver.watch.engine import Watch
from surely_solver.watch.policy import PlatformRules
from surely_solver.watch.store import Store


class BookRequest(BaseModel):
    spec: TripSpec
    itinerary: Itinerary
    name: str = "Traveller"
    agent: str = "Agent"


class AdvanceRequest(BaseModel):
    days: int = 7
    stop_on_action: bool = True


class DecideRequest(BaseModel):
    by: Literal["agent", "traveller"] = "agent"


class AddActivity(BaseModel):
    activity_id: str
    day: str
    start: str
    by: Literal["agent", "traveller"] = "traveller"


class Ask(BaseModel):
    question: str


class AgencyRequest(BaseModel):
    trips: int = 18


class ChangeRequest(BaseModel):
    kind: Literal["extend_city", "shorten_city", "shift_dates"]
    city: str | None = None
    days: int = 1


class DemoRequest(BaseModel):
    key: str = "mehra"


class BreakRequest(BaseModel):
    kind: str  # flight_cancelled | connection_retime | reconfirmation_failed | hotel_overbooked


def build_watch_router(get_engine: Callable[[], Engine], watch: Callable[[], Watch] | None = None) -> APIRouter:
    @lru_cache(maxsize=1)
    def default_watch() -> Watch:
        return Watch(get_engine, TBOClient(), Store(os.environ.get("WATCH_DB", "var/watch.db")))

    get = watch or default_watch
    r = APIRouter(prefix="/ws/watch", tags=["watch"])

    def guarded(fn):
        try:
            return fn()
        except KeyError as exc:
            raise HTTPException(404, f"not found: {exc}") from exc
        except (ValueError, SupplierError) as exc:
            raise HTTPException(409, str(exc)) from exc
        except httpx.TransportError as exc:
            raise HTTPException(503, "the TBO platform is not reachable (mock: start surely_tbosim on port 8010)") from exc

    @r.get("/health")
    def health() -> dict:
        """What the Live trips page shows when it cannot load: is the TBO platform reachable, and is the store open."""
        out: dict = {"watch": "ok", "tbo": "ok", "trips": 0}
        try:
            w = get()
            out["trips"] = len(w.trips())
        except Exception as exc:  # noqa: BLE001 - reported to the page, not raised
            out["watch"] = f"error: {exc}"
            return out
        try:
            out["tbo_clock"] = w.tbo.sim_now().isoformat()
        except Exception as exc:  # noqa: BLE001
            out["tbo"] = f"not reachable: {exc.__class__.__name__}"
        return out

    @r.get("/state")
    def state() -> dict:
        return guarded(_state)

    def _state() -> dict:
        w = get()
        trips = w.trips()
        issues = w.issues()
        by_trip: dict[str, list[dict]] = {}
        for i in issues:
            by_trip.setdefault(i["trip_id"], []).append(i)

        def brief(t: dict) -> dict:
            mine = by_trip.get(t["id"], [])
            ledger = t.get("ledger", [])
            return {k: t[k] for k in ("id", "name", "agent", "status", "departure", "return", "booked_at")} | {
                "route": [c["code"] for c in t["spec"]["cities"]],
                "travellers": t["itinerary"]["travellers"],
                "items": sum(i["status"] == "active" for i in t["items"]),
                "value": sum(i["paid"] for i in t["items"] if i["status"] == "active"),
                "saved": sum(e["amount"] for e in ledger if e["kind"] == "saving"),
                "open": sum(i["status"] == "open" for i in mine),
                "risk": w.risk(t, mine)}

        return {"summary": w.summary(), "rules": w.rules.model_dump(), "meter": w.meter(),
                "story": w.store.get("demo", "story", []),
                "trips": [brief(t) for t in trips],
                "issues": sorted(issues, key=lambda i: i["id"], reverse=True), "simulated": True}

    @r.post("/demo")
    def demo(body: DemoRequest = DemoRequest()) -> dict:
        if body.key not in DEMOS:
            raise HTTPException(422, f"no demo {body.key!r}; choose one of {', '.join(DEMOS)}")
        return guarded(lambda: setup_demo(get(), body.key))

    @r.get("/demos")
    def demos() -> list[dict]:
        return list_demos()

    @r.post("/agency")
    def agency(body: AgencyRequest = AgencyRequest()) -> dict:
        if not 1 <= body.trips <= 60:
            raise HTTPException(422, "trips must be between 1 and 60")
        return guarded(lambda: seed_agency_book(get(), body.trips))

    @r.post("/reset")
    def reset() -> dict:
        guarded(lambda: get().reset())
        return {"ok": True}

    @r.post("/book")
    def book(body: BookRequest) -> dict:
        return guarded(lambda: get().book(body.spec, body.itinerary, body.name, body.agent))

    @r.post("/advance")
    def advance(body: AdvanceRequest) -> dict:
        if not 1 <= body.days <= 400:
            raise HTTPException(422, "days must be between 1 and 400")
        return guarded(lambda: get().advance(body.days, body.stop_on_action))

    @r.get("/trips/{trip_id}")
    def trip(trip_id: str) -> dict:
        w = get()
        return guarded(lambda: w.trip(trip_id) | {"issues": w.issues(trip_id)})

    @r.post("/issues/{issue_id}/approve")
    def approve(issue_id: str, body: DecideRequest = DecideRequest()) -> dict:
        return guarded(lambda: get().approve(issue_id, decided_by=body.by))

    @r.post("/issues/{issue_id}/dismiss")
    def dismiss(issue_id: str) -> dict:
        return guarded(lambda: get().dismiss(issue_id))

    @r.post("/trips/{trip_id}/change")
    def change(trip_id: str, body: ChangeRequest) -> dict:
        return guarded(lambda: get().change_request(trip_id, body.kind, body.city, body.days))

    @r.get("/traveller/{trip_id}")
    def traveller(trip_id: str) -> dict:
        return guarded(lambda: concierge.traveller_view(get(), trip_id))

    @r.get("/trips/{trip_id}/suggestions")
    def suggestions(trip_id: str) -> dict:
        return guarded(lambda: {"suggestions": concierge.suggestions(get(), trip_id)})

    @r.post("/trips/{trip_id}/activities")
    def add_activity(trip_id: str, body: AddActivity) -> dict:
        return guarded(lambda: concierge.add_activity(get(), trip_id, body.activity_id, body.day, body.start, body.by))

    @r.post("/trips/{trip_id}/ask")
    def ask(trip_id: str, body: Ask) -> dict:
        if not body.question.strip():
            raise HTTPException(422, "ask a question")
        return guarded(lambda: concierge.ask(get(), trip_id, body.question[:500]))

    @r.post("/trips/{trip_id}/break")
    def break_trip(trip_id: str, body: BreakRequest) -> dict:
        return guarded(lambda: get().break_trip(trip_id, body.kind))

    @r.get("/rules")
    def rules() -> dict:
        return get().rules.model_dump()

    @r.put("/rules")
    def set_rules(body: PlatformRules) -> dict:
        get().set_rules(body)
        return body.model_dump()

    return r
