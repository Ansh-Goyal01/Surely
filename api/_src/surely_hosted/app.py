"""Surely as one deployable app: the planner, Trip Watch, the mock TBO platform and the gateway's booking layer, in
a single Python process. This is what runs on Vercel (see vercel.json and api/index.py). Locally the same app runs
with `uv run --package surely-hosted uvicorn surely_hosted.app:app --port 8080`, in place of the Go gateway.

Everything is under /api, exactly as the Go gateway serves it, so the web app is the same build in both setups.
The mock TBO platform is called in-process, so its state and Trip Watch's state always live in the same instance.
"""

from __future__ import annotations

import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# serverless file systems are read-only except /tmp; warm-up is skipped so a cold start answers sooner
_STATE = Path("/tmp" if os.environ.get("VERCEL") else os.environ.get("SURELY_STATE_DIR", "var"))
_STATE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("WATCH_DB", str(_STATE / "surely-watch.db"))
os.environ.setdefault("TBOSIM_DB", str(_STATE / "surely-tbosim.db"))
os.environ.setdefault("SOLVER_WARMUP", "0")

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from surely_tbosim.app import app as tbo_app  # noqa: E402
from surely_solver.app import app as solver_app, get_engine  # noqa: E402
from surely_solver.product.routes import build_router  # noqa: E402
from surely_solver.watch.client import TBOClient  # noqa: E402
from surely_solver.watch.engine import Watch  # noqa: E402
from surely_solver.watch.routes import build_watch_router  # noqa: E402
from surely_solver.watch.store import Store  # noqa: E402

from surely_hosted.agent import Agent  # noqa: E402
from surely_hosted.bookings import (  # noqa: E402
    SECRET_SHARED, ApprovalRequired, Approvals, BadSeal, Bookings, NotFound, WrongState, ask, seal, unseal)

TODAY = os.environ.get("SURELY_TODAY", "2027-05-20")  # the demo clock, as in the gateway
_HERE = Path(__file__).resolve()
REPORTS = Path(os.environ.get("REPORTS_DIR") or next(
    (p for p in (_HERE.parents[1] / "reports", _HERE.parents[2] / "eval" / "reports") if p.is_dir()), _HERE.parents[2] / "eval" / "reports"))

_solver = TestClient(solver_app, raise_server_exceptions=False)  # in-process: lifespan does not run, no network
_tbo = TestClient(tbo_app)


def solver(method: str, path: str, body: Any = None) -> Any:
    r = _solver.request(method, path, json=body)
    if r.status_code >= 400:
        raise HTTPException(r.status_code if r.status_code < 500 else 502,
                            r.json().get("detail") if r.headers.get("content-type", "").startswith("application/json") else r.text)
    return r.json()


_watch: Watch | None = None
_watch_lock = threading.Lock()


def get_watch() -> Watch:
    global _watch
    with _watch_lock:
        if _watch is None:
            _watch = Watch(get_engine, TBOClient(http=_tbo), Store(os.environ["WATCH_DB"]))
        return _watch


bookings = Bookings()
approvals = Approvals()
agent = Agent(lambda path, body: solver("POST", path, body))
proposals: dict[str, dict] = {}
shared: dict[str, dict] = {}
audit: list[dict] = []
_seq = {"proposal": 0}


def record(actor: str, action: str, resource: str = "", detail: str = "") -> None:
    audit.append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "actor": actor, "action": action,
                  "resource": resource, "detail": detail})
    del audit[:-500]


app = FastAPI(title="Surely (hosted)", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.exception_handler(NotFound)
def _nf(_: Request, exc: NotFound) -> JSONResponse:
    return JSONResponse({"error": "not_found", "detail": str(exc)}, 404)


@app.exception_handler(WrongState)
def _ws(_: Request, exc: WrongState) -> JSONResponse:
    return JSONResponse({"error": "wrong_state", "detail": str(exc)}, 409)


@app.exception_handler(BadSeal)
def _bs(_: Request, exc: BadSeal) -> JSONResponse:
    return JSONResponse({"error": "bad_seal", "detail": str(exc)}, 400)


@app.exception_handler(ApprovalRequired)
def _ar(_: Request, exc: ApprovalRequired) -> JSONResponse:
    return JSONResponse({"error": "approval_required", "detail": str(exc)}, 403)


# ---- meta -----------------------------------------------------------------------------------------------------------
@app.get("/api/hello")
def hello() -> dict:
    """Same shape as the gateway's /api/hello: the gateway's own status, then the solver's /health relayed."""
    return {"status": "ok", "service": "surely-hosted", "solver": _solver.get("/health").json()}


@app.get("/api/meta")
def meta() -> dict:
    return {"today": TODAY, "llm": "live" if agent.live else "mock", "synthetic": True,
            "note": "all inventory, prices and bookings are SIMULATED", "hosted": True, "shared_state": SECRET_SHARED,
            "agent": {"live": agent.live, "providers": agent.statuses()}}


@app.get("/api/cities")
def cities() -> Any:
    return solver("GET", "/inventory/cities")


@app.get("/api/reports/{name}")
def report(name: str) -> FileResponse:
    p = (REPORTS / name).resolve()
    if p.parent != REPORTS.resolve() or not p.is_file():
        raise HTTPException(404, "report not found")
    return FileResponse(p)


@app.post("/api/demo/reset")
def reset() -> dict:
    bookings.reset()
    approvals.reset()
    proposals.clear()
    record("gateway", "demo_reset")
    return {"status": "reset"}


@app.get("/api/audit")
def get_audit() -> list[dict]:
    return audit


# ---- approvals and bookings ------------------------------------------------------------------------------------------
class ApprovalBody(BaseModel):
    action: str
    resource: str
    approver: str = "advisor"


class ActBody(BaseModel):
    approval_token: str = ""
    idempotency_key: str = ""
    item_id: str = ""
    seal: str = ""  # the booking as the browser last saw it, in case this instance has never seen it
    proposal_seal: str = ""  # the same for a repair proposal


class RestoreBody(BaseModel):
    seal: str


def ensure(bid: str, token: str) -> None:
    """Bring the booking up to date from the browser's sealed copy: this instance may never have seen it, or may hold
    an older copy than the one another instance last returned (restore keeps whichever is newer)."""
    if token:
        if unseal(token).get("id") != bid:
            raise BadSeal("the saved booking is for a different id")
        b = bookings.restore(token)
        if b["id"] != bid:
            raise BadSeal("the saved booking is for a different id")
        approvals.seed(unseal(token).get("spent", []) + b.get("spent", []))


def approve_on(bid: str, token: str, action: str, resource: str) -> None:
    """Spend an approval and record it inside the booking, so the seal it returns carries the spend to every instance."""
    bookings.mark_spent(bid, approvals.check(token, action, resource)["n"])


@app.post("/api/approvals")
def approve(body: ApprovalBody) -> dict:
    token, exp = approvals.issue(body.action, body.resource, body.approver)
    record(body.approver, "approval_issued", body.resource, body.action)
    return {"approval_token": token, "expires_at": datetime.fromtimestamp(exp, timezone.utc).isoformat()}


def attach_policies(bid: str) -> None:
    b = bookings.get(bid)
    try:
        pol = solver("POST", "/policies", {"itinerary": b["itinerary"], "now": TODAY})
    except HTTPException as exc:
        record("gateway", "policies_unavailable", bid, str(exc.detail))
        return
    bookings.set_policies(bid, {p["item_id"]: p for p in pol if p.get("item_id")}, TODAY)


@app.get("/api/trips")
def list_trips() -> list[dict]:
    return [bookings.get(k) for k in sorted(bookings.bookings)]


@app.post("/api/trips/restore")
def restore_trip(body: RestoreBody) -> dict:
    b = bookings.restore(body.seal)
    record("gateway", "booking_restored", b["id"], b["status"])
    return b


@app.get("/api/trips/{bid}")
def get_trip(bid: str) -> dict:
    return bookings.get(bid)


@app.post("/api/trips/{bid}/hold")
def hold(bid: str, body: ActBody) -> dict:
    ensure(bid, body.seal)
    approve_on(bid, body.approval_token, "hold_trip", bid)
    saga, b = bookings.hold(bid, body.idempotency_key or "default")
    return {"saga": saga, "booking": b}


@app.post("/api/trips/{bid}/book")
def book(bid: str, body: ActBody) -> dict:
    ensure(bid, body.seal)
    approve_on(bid, body.approval_token, "book_trip", bid)
    saga, b = bookings.confirm(bid, body.idempotency_key or "default")
    if saga["status"] == "completed":
        attach_policies(bid)
        b = bookings.get(bid)
    return {"saga": saga, "booking": b}


@app.post("/api/trips/{bid}/cancel")
def cancel(bid: str, body: ActBody) -> dict:
    ensure(bid, body.seal)
    approve_on(bid, body.approval_token, "cancel_item", f"{bid}:{body.item_id}")
    saga, b = bookings.cancel_item(bid, body.item_id, body.idempotency_key or "default")
    return {"saga": saga, "booking": b}


class AskBody(BaseModel):
    question: str
    seal: str = ""


@app.post("/api/trips/{bid}/ask")
def ask_trip(bid: str, body: AskBody) -> dict:
    ensure(bid, body.seal)
    return ask(bookings.get(bid), body.question[:500])


class DisruptBody(BaseModel):
    trip_id: str
    disruption: dict
    seal: str = ""


@app.post("/api/disruptions")
def disrupt(body: DisruptBody) -> dict:
    ensure(body.trip_id, body.seal)
    b = bookings.get(body.trip_id)
    d = {"at": TODAY} | body.disruption
    resp = solver("POST", "/repair", {"spec": b["spec"], "itinerary": b["itinerary"], "disruption": d, "keep": []})
    out = {k: resp.get(k) for k in ("status", "alert", "proposal", "comparison", "seconds", "note")}
    if resp.get("status") == "ok" and resp.get("proposal"):
        _seq["proposal"] += 1
        pid = f"RP-{secrets.token_hex(4).upper()}"
        proposals[pid] = {"booking_id": body.trip_id, "proposal": resp["proposal"]}
        out["proposal_id"] = pid
        out["proposal_seal"] = seal({"pid": pid} | proposals[pid])
    record("gateway", f"repair_proposed_{resp.get('status')}", body.trip_id, out.get("proposal_id", ""))
    return out


@app.post("/api/repairs/{pid}/apply")
def apply_repair(pid: str, body: ActBody) -> dict:
    p = proposals.get(pid)
    if p is None and body.proposal_seal:
        rec = unseal(body.proposal_seal)
        if rec.get("pid") != pid:
            raise BadSeal("the saved proposal is for a different id")
        p = proposals[pid] = {"booking_id": rec["booking_id"], "proposal": rec["proposal"]}
    if p is None:
        raise NotFound("repair proposal not found")
    ensure(p["booking_id"], body.seal)
    approve_on(p["booking_id"], body.approval_token, "apply_repair", pid)
    saga, b = bookings.apply_repair(p["booking_id"], f"{pid}:{body.idempotency_key or 'default'}", p["proposal"])
    if saga["status"] == "completed":
        attach_policies(p["booking_id"])
        b = bookings.get(p["booking_id"])
    return {"saga": saga, "booking": b}


# ---- the planner's own routes that the gateway adds ----------------------------------------------------------------
class TurnBody(BaseModel):
    message: str
    state: dict | None = None


@app.post("/api/ws/turn")
def turn(body: TurnBody) -> dict:
    state = dict(body.state or {})
    state.setdefault("today", TODAY)
    itn = state.get("itinerary") or {}
    trip_cities = [s["city"] for s in itn.get("stays", [])] or [c["code"] for c in (state.get("brief") or {}).get("cities", [])]
    intent, info = agent.intent(body.message, state.get("brief"), bool(itn.get("stays")), trip_cities)
    payload: dict[str, Any] = {"message": body.message, "state": state}
    if intent is not None:
        payload["intent"] = intent
    out = solver("POST", "/ws/turn", payload)
    out["agent"] = info
    return out


class RegisterBody(BaseModel):
    spec: dict
    itineraries: list[dict]


@app.post("/api/ws/register")
def register(body: RegisterBody) -> dict:
    out = []
    for itn in body.itineraries:
        proof = solver("POST", "/check", {"spec": body.spec, "itinerary": itn})
        passed = sum(1 for c in proof["checks"] if c["passed"])
        if passed != len(proof["checks"]):
            raise HTTPException(409, "itinerary did not pass every check")
        itn = itn | {"proof": proof}
        b = bookings.create(body.spec, itn)
        attach_policies(b["id"])
        b = bookings.get(b["id"])
        out.append({"booking_id": b["id"], "seal": b["seal"], "label": itn.get("label", ""), "total_cost": itn.get("total_cost", 0),
                    "utility": itn.get("utility", 0), "free_cancellation_items": itn.get("free_cancellation_items", 0),
                    "checks_passed": passed, "checks_total": len(proof["checks"]), "itinerary": itn})
    return {"options": out}


class ShareBody(BaseModel):
    token: str = ""
    payload: Any = None


@app.post("/api/ws/share")
def share(body: ShareBody) -> dict:
    token = body.token or secrets.token_hex(8)
    shared[token] = {"payload": body.payload, "approved": False}
    return {"token": token}


@app.get("/api/ws/shared/{token}")
def get_shared(token: str) -> dict:
    if token not in shared:
        raise NotFound("this link is not known to this server (links live as long as the demo instance)")
    return shared[token]


@app.post("/api/ws/shared/{token}/approve")
def approve_shared(token: str) -> dict:
    if token not in shared:
        raise NotFound("unknown quote")
    shared[token] |= {"approved": True, "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    record("client", "quote_approved", token, "simulated approval")
    return shared[token]


# ---- everything else under /api/ws comes straight from the solver: the planner and Trip Watch -----------------------
app.include_router(build_router(get_engine), prefix="/api")
app.include_router(build_watch_router(get_engine, get_watch), prefix="/api")
