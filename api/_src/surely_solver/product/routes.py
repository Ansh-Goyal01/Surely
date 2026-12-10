"""HTTP routes of the product layer (`/ws/*`). Stateless: the browser holds the trip and sends it with each call.

Every route re-checks the posted itinerary with the independent checker before building anything on it, so a stale or
tampered trip is refused instead of being decorated with a day-by-day plan.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.engine import Engine
from surely_solver.product import documents, facts, intent as intent_mod, share
from surely_solver.product.brief import Brief, chips, to_spec
from surely_solver.product.bygo import before_you_go
from surely_solver.product.compare import compare
from surely_solver.product.costs import breakdown, money_calendar
from surely_solver.product.day_edits import DayEdit, alternatives, apply_day_edit, movable_days
from surely_solver.product.dayplan import build_day_plan
from surely_solver.product.diverse import restricted_catalog
from surely_solver.product.edits import EditResult, apply_brief_change
from surely_solver.product.labels import Labeler
from surely_solver.product.mapdata import build_map
from surely_solver.product.turn import TurnResult, TurnState, run_turn
from surely_solver.product.workspace import Followup, WorkspacePlan, followups, plan_workspace, stream_plan

_labelers: dict[int, Labeler] = {}


def labeler_for(engine: Engine) -> Labeler:
    if id(engine) not in _labelers:
        _labelers[id(engine)] = Labeler(engine.cat)
    return _labelers[id(engine)]


class PlanBody(BaseModel):
    brief: Brief
    today: date | None = None


class TurnBody(BaseModel):
    message: str
    state: TurnState | None = None
    intent: dict[str, Any] | None = None  # produced by a real language model in the gateway; validated here
    today: date | None = None


class EditBody(BaseModel):
    brief: Brief
    itinerary: Itinerary | None = None
    today: date | None = None


class DayEditBody(BaseModel):
    brief: Brief
    itinerary: Itinerary
    edit: DayEdit
    today: date | None = None


class ItnBody(BaseModel):
    brief: Brief
    itinerary: Itinerary
    today: date | None = None
    status: dict[str, str] = {}


class AlternativesBody(ItnBody):
    activity_id: str


class DocBody(ItnBody):
    booking: dict[str, Any] | None = None  # the gateway's booking (item statuses and references), for vouchers


class QuoteBody(ItnBody):
    quote: share.QuoteInput = share.QuoteInput()


class FollowBody(BaseModel):
    brief: Brief
    cheapest_total: int


class CompareItem(BaseModel):
    itinerary: Itinerary
    differs: list[str] = []


class CompareBody(BaseModel):
    brief: Brief
    options: list[CompareItem]
    today: date | None = None


class IntentBody(BaseModel):
    message: str
    brief: Brief | None = None
    has_trip: bool = False
    trip_cities: list[str] = []


INTENT_SYSTEM = """You translate a traveller's message into ONE JSON object (an "Intent") and nothing else.
You never state prices, times, availability or facts: code and a sourced facts store do that. Only translate.
Schema:
{"kind": "plan|discover|edit|ask|select|book|greet|unknown",
 "brief_patch": {adults, children, child_ages, origin(IATA code), depart("YYYY-MM-DD", June 2027 only), flex_days, nights,
   cities:[{"code": "ROM", "must": true}], budget(total INR integer), budget_per_person(bool), pace(relaxed|moderate|packed),
   min_stars, interests[museums|food|history|architecture|nightlife|beaches|temples|nature|shopping|cooking]},
 "ops": [{"op": "light_day", "n": 4} | {"op": "rest_day", "n": 3} | {"op": "add_must_do", "tag": "cooking", "city": "FLR", "name": null}
   | {"op": "hotel_area", "city": "ROM", "area": "near_transport|quiet|central"} | {"op": "food_add", "value": ["vegetarian"]}
   | {"op": "accessibility_add", "value": ["wheelchair"]} | {"op": "swap_city", "from": "BCN", "to": "AMS"}
   | {"op": "add_city", "city": "PAR"} | {"op": "remove_city", "city": "PRG"}],
 "topic": "visa|insurance|weather|packing|holidays|money|connectivity|transport|food|safety|phrases|costs|cancellation|day|explain|accessibility" (for kind ask),
 "city": "city code or null", "day": null, "option": "cheapest|best_experience|most_flexible|null", "region": "europe|asia|null"}
Use "plan" when cities are named, "discover" when the traveller has no cities (only a region or preferences), "edit" for changes to
an existing trip, "ask" for questions about visas, weather, packing, rules, money or the trip itself. Omit fields you do not know.
"A family of four" means adults 2 and children 2. "Make day 4 lighter" is {"op": "light_day", "n": 4}. "A cooking class in Florence"
is add_must_do with tag "cooking" and city "FLR". "We are vegetarian" is food_add ["vegetarian"]. Never invent city codes.
City codes: """


def build_router(get_engine: Callable[[], Engine]) -> APIRouter:
    router = APIRouter(prefix="/ws", tags=["workspace"])

    def prepared(body: ItnBody, engine: Engine) -> tuple[Labeler, Any, Any]:
        lab = labeler_for(engine)
        cat = restricted_catalog(engine.cat, body.brief.hotel_areas)
        spec = to_spec(body.brief, cat)
        proof = engine.checker.check(body.itinerary, spec)
        if not proof.passed:
            raise HTTPException(409, f"This trip no longer passes the checker ({', '.join(proof.failed_ids)}). Re-plan it.")
        return lab, cat, spec

    @router.post("/plan", response_model=WorkspacePlan)
    def plan(body: PlanBody, engine: Engine = Depends(get_engine)) -> WorkspacePlan:
        return plan_workspace(engine, labeler_for(engine), body.brief, today=body.today or date.today())

    @router.post("/plan/stream")
    def plan_stream(body: PlanBody, engine: Engine = Depends(get_engine)) -> StreamingResponse:
        events = stream_plan(engine, labeler_for(engine), body.brief, today=body.today or date.today())
        return StreamingResponse((f"data: {json.dumps(e, default=str)}\n\n" for e in events), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @router.post("/turn", response_model=TurnResult)
    def turn(body: TurnBody, engine: Engine = Depends(get_engine)) -> TurnResult:
        lab = labeler_for(engine)
        state = body.state or TurnState(today=body.today or date.today())
        parsed = intent_mod.validate(body.intent, body.message) if body.intent else None
        return run_turn(engine, lab, body.message, state, intent=parsed)

    @router.post("/edit", response_model=EditResult)
    def edit(body: EditBody, engine: Engine = Depends(get_engine)) -> EditResult:
        return apply_brief_change(engine, body.brief, body.itinerary, today=body.today or date.today(), lab=labeler_for(engine))

    @router.post("/day-edit", response_model=EditResult)
    def day_edit(body: DayEditBody, engine: Engine = Depends(get_engine)) -> EditResult:
        """Lock, unlock, swap or move one activity: a minimal-change re-solve the traveller confirms before it applies."""
        return apply_day_edit(engine, body.brief, body.itinerary, body.edit, today=body.today or date.today(), lab=labeler_for(engine))

    @router.post("/alternatives")
    def activity_options(body: AlternativesBody, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
        """What an activity could be swapped for, and which days it could move to."""
        lab = labeler_for(engine)
        return {"alternatives": [a.model_dump(mode="json") for a in alternatives(engine.cat, lab, body.brief, body.itinerary, body.activity_id)],
                "days": [d.isoformat() for d in movable_days(engine.cat, body.brief, body.itinerary, body.activity_id)]}

    @router.post("/followups", response_model=list[Followup])
    def follow(body: FollowBody, engine: Engine = Depends(get_engine)) -> list[Followup]:
        return followups(engine, labeler_for(engine), body.brief, body.cheapest_total)

    @router.post("/compare")
    def compare_route(body: CompareBody, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
        lab, cat = labeler_for(engine), restricted_catalog(engine.cat, body.brief.hotel_areas)
        return compare([(o.itinerary, o.differs) for o in body.options], body.brief, cat, lab,
                       today=body.today or date.today()).model_dump(mode="json")

    @router.post("/workspace")
    def workspace(body: ItnBody, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
        """Everything the tabs need for one trip: day by day, map, costs, money calendar and the Before-you-go pack."""
        lab, cat, spec = prepared(body, engine)
        today = body.today or date.today()
        plan = build_day_plan(body.itinerary, body.brief, cat, lab, today=today, status=body.status)
        return {"validated": True, "spec": spec.model_dump(mode="json"),
                "dayplan": plan.model_dump(mode="json"),
                "costs": breakdown(body.itinerary, body.brief, cat, lab).model_dump(mode="json"),
                "calendar": money_calendar(body.itinerary, cat, lab, today).model_dump(mode="json"),
                "bygo": before_you_go(body.itinerary, body.brief, cat, lab).model_dump(mode="json"),
                "map": build_map(body.itinerary, cat, lab).model_dump(mode="json"),
                "chips": chips(body.brief, {c.code: c.name for c in cat.inv.cities})}

    def _bundle(body: ItnBody, engine: Engine):
        lab, cat, _spec = prepared(body, engine)
        today = body.today or date.today()
        plan = build_day_plan(body.itinerary, body.brief, cat, lab, today=today, status=body.status)
        return lab, cat, today, plan, breakdown(body.itinerary, body.brief, cat, lab)

    def _pdf(data: bytes, name: str) -> Response:
        return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})

    @router.post("/doc/itinerary")
    def doc_itinerary(body: ItnBody, engine: Engine = Depends(get_engine)) -> Response:
        lab, _cat, today, plan, costs = _bundle(body, engine)
        return _pdf(documents.itinerary_pdf(body.itinerary, body.brief, plan, costs, lab, today), "surely-itinerary.pdf")

    @router.post("/doc/visa")
    def doc_visa(body: DocBody, engine: Engine = Depends(get_engine)) -> Response:
        lab, cat, today, plan, _costs = _bundle(body, engine)
        return _pdf(documents.visa_support_pdf(body.itinerary, body.brief, plan, cat, lab, body.booking, today), "surely-visa-support-itinerary.pdf")

    @router.post("/doc/wallet")
    def doc_wallet(body: DocBody, engine: Engine = Depends(get_engine)) -> Response:
        lab, cat, _today, _plan, _costs = _bundle(body, engine)
        return _pdf(documents.wallet_pdf(body.itinerary, body.brief, cat, lab, body.booking or {}), "surely-wallet.pdf")

    @router.post("/quote", response_model=share.QuoteResult)
    def quote(body: QuoteBody, engine: Engine = Depends(get_engine)) -> share.QuoteResult:
        prepared(body, engine)
        return share.build_quote(body.itinerary, body.brief, body.quote, body.today or date.today())

    @router.post("/doc/quote")
    def doc_quote(body: QuoteBody, engine: Engine = Depends(get_engine)) -> Response:
        lab, _cat, today, plan, _costs = _bundle(body, engine)
        result = share.build_quote(body.itinerary, body.brief, body.quote, today)
        return _pdf(documents.quote_pdf(result, body.itinerary, body.brief, plan, lab), f"{result.client_view.quote_no}.pdf")

    @router.post("/share/ics")
    def share_ics(body: ItnBody, engine: Engine = Depends(get_engine)) -> Response:
        lab, cat, _today, plan, _costs = _bundle(body, engine)
        text = share.to_ics(body.itinerary, plan, cat, name="Surely trip: " + " > ".join(lab.city_name(s.city) for s in sorted(body.itinerary.stays, key=lambda s: s.check_in)),
                            now=datetime.now(timezone.utc))
        return Response(content=text, media_type="text/calendar", headers={"Content-Disposition": 'attachment; filename="surely-trip.ics"'})

    @router.post("/share/whatsapp")
    def share_whatsapp(body: ItnBody, engine: Engine = Depends(get_engine)) -> dict[str, str]:
        lab, cat, _today, plan, costs = _bundle(body, engine)
        return {"text": share.whatsapp_text(body.itinerary, body.brief, plan, cat, costs)}

    @router.post("/chips")
    def brief_chips(brief: Brief, engine: Engine = Depends(get_engine)) -> list[dict[str, Any]]:
        return chips(brief, {c.code: c.name for c in engine.cat.inv.cities})

    @router.post("/intent/prompt")
    def intent_prompt(body: IntentBody, engine: Engine = Depends(get_engine)) -> dict[str, str]:
        codes = ", ".join(f"{c.name}={c.code}" for c in engine.cat.inv.cities)
        context = ""
        if body.brief is not None:
            context = ("\nCurrent trip (for edits and questions): cities " + ", ".join(body.trip_cities or body.brief.city_codes())
                       + f", {body.brief.nights} nights from {body.brief.depart}, budget {body.brief.budget} INR.")
        return {"system": INTENT_SYSTEM + codes + ".", "user": body.message + context}

    @router.post("/intent/validate")
    def intent_validate(raw: dict[str, Any], engine: Engine = Depends(get_engine)) -> dict[str, Any]:
        parsed = intent_mod.validate(raw, str(raw.get("text", "")))
        return {"valid": parsed is not None, "intent": parsed.model_dump(mode="json") if parsed else None}

    @router.post("/intent/parse")
    def intent_parse(body: IntentBody, engine: Engine = Depends(get_engine)) -> dict[str, Any]:
        return intent_mod.parse(body.message, engine.cat, has_trip=body.has_trip, trip_cities=body.trip_cities).model_dump(mode="json")

    @router.get("/facts/sources")
    def fact_sources() -> dict[str, Any]:
        guides = facts._load("guides.json").get("facts", [])
        sources: dict[str, dict[str, str]] = {}
        for f in guides:
            sources.setdefault(f["source_url"], {**facts.source_of(f), "verification": f.get("verification", "")})
        for name in ("climate", "holidays", "fx"):
            d = facts._load(f"{name}.json")
            if d:
                sources.setdefault(d["source_url"], {"name": d["source_name"], "url": d["source_url"], "licence": d["licence"], "checked": d["last_checked"], "verification": "computed from the dataset"})
        return {"count": len(guides), "countries": sorted(facts.countries_covered()), "sources": list(sources.values())}

    return router
