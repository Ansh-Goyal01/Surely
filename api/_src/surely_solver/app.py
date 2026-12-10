"""FastAPI entry point.
Run: uv run --package surely-solver uvicorn surely_solver.app:app --host 127.0.0.1 --port 8001
"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from functools import lru_cache
from pathlib import Path

import ortools
from fastapi import Depends, FastAPI
from pydantic import BaseModel, ValidationError
from surely_inventory.tools import load, load_default
from surely_models import Itinerary, ProofCard, Relaxation, TripSpec

from surely_solver.disruption import Disruption
from surely_solver.engine import Engine, PlanResponse, RepairResponse
from surely_solver.guard import Alert
from surely_solver.planner import SLOTS
from surely_solver.policies import ItemPolicy, item_policies
from surely_solver.product.routes import build_router
from surely_solver.recommend import Recommendation, recommend
from surely_solver.relax import probe
from surely_solver.samples import make_spec
from surely_solver.smoke import run_smoke_solve
from surely_solver.watch.routes import build_watch_router

@lru_cache(maxsize=1)
def get_engine() -> Engine:
    path = os.environ.get("INVENTORY_FIXTURE")
    return Engine(load(Path(path)) if path else load_default())


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Keep the service warm: load and index the inventory and run one small solve before accepting requests,
    so the first traveller does not pay for loading, indexing and the solver's first-use setup."""
    if os.environ.get("SOLVER_WARMUP", "1") != "0":  # SOLVER_WARMUP=0: start cold (used to measure the difference)
        engine = get_engine()
        try:
            engine.plan(make_spec(("ROM", "BCN"), nights=4, budget=2_000_000), relax=False)
        except ValueError as exc:  # a custom inventory without these cities: start anyway, only colder
            logging.getLogger("surely.solver").warning("warm-up solve skipped: %s", exc)
    yield


app = FastAPI(title="Surely solver", lifespan=lifespan)
app.include_router(build_router(get_engine))  # Phase 7 product layer: /ws/* (plan, turn, edit, workspace, ...)
app.include_router(build_watch_router(get_engine))  # Trip Watch: post-booking engine over the TBO APIs, /ws/watch/*


class PlanRequest(BaseModel):
    spec: TripSpec
    time_limit: float = 0.7


class CheckRequest(BaseModel):
    spec: TripSpec
    itinerary: Itinerary


class PoliciesRequest(BaseModel):
    itinerary: Itinerary
    now: date


class GuardRequest(BaseModel):
    itinerary: Itinerary
    disruption: Disruption


class RepairRequest(BaseModel):
    spec: TripSpec
    itinerary: Itinerary
    disruption: Disruption
    keep: list[str] = []
    time_limit: float = 1.0


class RecommendRequest(BaseModel):
    origin: str = "DEL"
    interests: list[str] = []
    month: int = 6
    travellers: int = 2
    budget: int = 400_000
    nights: int = 4
    limit: int = 6


@app.get("/health")
def health(engine: Engine = Depends(get_engine)) -> dict[str, object]:
    return {
        "status": "ok",
        "service": "solver",
        "ortools": ortools.__version__,
        "cpsat_smoke": run_smoke_solve(),
        "inventory": {"synthetic": engine.inv.synthetic, "seed": engine.inv.seed,
                      "window": [engine.inv.window_start.isoformat(), engine.inv.window_end.isoformat()]},
    }


@app.post("/plan", response_model=PlanResponse)
def plan(req: PlanRequest, engine: Engine = Depends(get_engine)) -> PlanResponse:
    return engine.plan(req.spec, time_limit=req.time_limit)


@app.post("/check", response_model=ProofCard)
def check(req: CheckRequest, engine: Engine = Depends(get_engine)) -> ProofCard:
    return engine.checker.check(req.itinerary, req.spec)


@app.post("/probe", response_model=list[Relaxation])
def probe_relaxations(req: PlanRequest, engine: Engine = Depends(get_engine)) -> list[Relaxation]:
    """Solver-probed relaxations: what would a follow-up answer change (cost / feasibility)?"""
    return probe(req.spec, engine.cat)


@app.post("/policies", response_model=list[ItemPolicy])
def policies(req: PoliciesRequest, engine: Engine = Depends(get_engine)) -> list[ItemPolicy]:
    return item_policies(req.itinerary, engine.cat, req.now)


@app.post("/guard", response_model=Alert | None)
def guard(req: GuardRequest, engine: Engine = Depends(get_engine)) -> Alert | None:
    return engine.guard(req.itinerary, req.disruption)


@app.post("/repair", response_model=RepairResponse)
def repair(req: RepairRequest, engine: Engine = Depends(get_engine)) -> RepairResponse:
    return engine.repair(req.spec, req.itinerary, req.disruption, keep=frozenset(req.keep), time_limit=req.time_limit)


@app.post("/recommend", response_model=list[Recommendation])
def recommend_destinations(req: RecommendRequest, engine: Engine = Depends(get_engine)) -> list[Recommendation]:
    return recommend(engine.cat, origin=req.origin, interests=req.interests, month=req.month,
                     travellers=req.travellers, budget=req.budget, nights=req.nights, limit=req.limit)


@app.post("/spec/validate")
def validate_spec(payload: dict) -> dict[str, object]:
    """Validate LLM output against the TripSpec schema (the gateway retries once with these errors)."""
    try:
        return {"valid": True, "spec": TripSpec.model_validate(payload).model_dump(mode="json")}
    except ValidationError as exc:
        return {"valid": False, "errors": [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]}


@app.get("/spec/schema")
def spec_schema() -> dict[str, object]:
    return TripSpec.model_json_schema()


@app.get("/inventory/cities")
def cities(engine: Engine = Depends(get_engine)) -> list[dict[str, object]]:
    return [{"code": c.code, "name": c.name, "country": c.country, "tags": c.tags, "hub": c.hub}
            for c in engine.inv.cities]


@app.get("/meta/slots")
def slots() -> dict[str, list[str]]:
    return {k: [v[0].isoformat(), v[1].isoformat()] for k, v in SLOTS.items()}
