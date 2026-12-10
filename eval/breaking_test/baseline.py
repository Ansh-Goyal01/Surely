"""The LLM-only baseline: same request, same inventory, same output schema as Surely.

Run 1 is the single temperature-0 attempt. The "corrected" baseline gets up to 3 further
attempts, each told exactly which checker constraints its previous plan violated: a
deliberately stronger baseline than a plain chatbot. Every prompt and reply is saved.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from surely_checker import Checker
from surely_models import Inventory

from breaking_test.digest import inventory_digest
from breaking_test.llm import LLM
from breaking_test.requests import Request
from breaking_test.scoring import Verdict, counts, verdict_for_reply

MAX_CORRECTIONS = 3

SYSTEM = """You are a precise travel planner. Build ONE complete itinerary using ONLY the inventory given.
You must do all arithmetic yourself. Reply with a single JSON object and nothing else.

HARD CONSTRAINTS (all must hold):
H1 continuity: you are in the city of every night's hotel; a hotel stay is needed for every night away from home, none at home.
H2 connections on the same day need at least the airport's minimum connection time (compare in UTC).
H3 check-in: arrival time + transfer duration must not be earlier than the hotel's check-in time (no early check-in exists). Each stay needs an arrival and a departure transfer item.
H4 activities: open weekday, inside opening hours, inside the stay in that city, no time overlaps; not before you reach the hotel on arrival day; must end 120 minutes + transfer before the departing flight on departure day.
H5 total cost within budget.
H6 rooms x max_occupancy >= travellers.
H7 seats_left >= travellers on every flight; rooms_left >= rooms on every night.
H8 start and end at the origin, leave on/after the earliest departure date, be home by the latest return date.
H9 nights per city within [min_nights, max_nights]; total nights within the requested total; each city visited once.
H10 every must-visit city is included.
H11 all dates/times consistent across time zones (arr_local = dep_local + duration, converted to the arrival city's local time).
H12 every price equals the inventory price (flight price x travellers; hotel rate x rooms per night; transfer price x ceil(travellers/4); activity price x travellers). total_cost is the sum of all of them.
Also: hotel stars >= min_stars; every required activity must be included.

If NO itinerary can satisfy every hard constraint, reply {"infeasible": true, "reason": "..."} instead.

OUTPUT: {"id":"llm","label":"llm","travellers":N,
 "flights":[{"flight_id","origin","dest","dep_local":"YYYY-MM-DDTHH:MM:SS","arr_local":"...","price_per_pax":int}],
 "stays":[{"hotel_id","city","check_in":"YYYY-MM-DD","check_out":"YYYY-MM-DD","rooms":int,"nightly_rates":[int per night, per room],"total":int}],
 "transfers":[{"city","kind":"arrival"|"departure","flight_id","duration_min":int,"price":int}],
 "activities":[{"activity_id","city","day":"YYYY-MM-DD","start_local":"...","end_local":"...","price_per_pax":int}],
 "total_cost":int,"utility":0,"free_cancellation_items":0}"""


def build_prompt(req: Request, inv: Inventory) -> str:
    return (f"REQUEST (natural language):\n{req.text}\n\nREQUEST (structured, identical meaning):\n"
            f"{req.spec.model_dump_json()}\n\nINVENTORY:\n{inventory_digest(inv, req.spec)}")


@dataclass
class BaselineResult:
    single: Verdict
    corrected: Verdict
    attempts: int
    input_tokens: int
    output_tokens: int


def _feedback(v: Verdict) -> str:
    return (f"That answer failed the independent checker: {v.detail}\n"
            "Fix every violation and reply with the full corrected JSON only (or the infeasible JSON).")


FINAL = ("valid", "correct_infeasible", "wrong_infeasible")


def rescore_saved(req: Request, checker: Checker, path: Path, model: str) -> BaselineResult | None:
    """Re-judge a transcript saved by an earlier run of the same model and prompt (used by --resume).

    The replies are the model's own words from that run; the checker re-scores them deterministically, so a
    resumed run gives exactly the verdicts the uninterrupted run would have given."""
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    attempts = saved.get("attempts", [])
    if (saved.get("system") != SYSTEM or saved.get("requested_model") != model or not attempts
            or "input_tokens" not in attempts[0]):
        return None
    verdicts = [verdict_for_reply(a["reply"], req.spec, checker, req.expected) for a in attempts]
    last = verdicts[-1]
    if last.outcome not in FINAL and len(verdicts) < 1 + MAX_CORRECTIONS:
        return None  # the earlier run stopped mid-correction; redo this request
    return BaselineResult(verdicts[0], last, len(verdicts), sum(a["input_tokens"] for a in attempts),
                          sum(a["output_tokens"] for a in attempts))


def partial_summary(scored: list[tuple[str, BaselineResult]], model: str, total: int) -> dict | None:
    """Summarise transcripts an interrupted run saved, as (tier, result) pairs. Kept apart from the systems table
    on purpose: a few requests, often only the easiest tier, are not a like-for-like comparison."""
    if not scored:
        return None
    return {"status": "partial", "model": model, "requests_scored": len(scored), "of": total,
            "tiers": dict(Counter(tier for tier, _ in scored)),
            "single": counts([r.single for _, r in scored]), "corrected": counts([r.corrected for _, r in scored])}


def run_baseline(req: Request, inv: Inventory, checker: Checker, llm: LLM, run_dir: Path,
                 resume: bool = False) -> BaselineResult:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / f"{req.id}.json"
    if resume and (cached := rescore_saved(req, checker, path, llm.cfg.model)) is not None:
        return cached
    messages = [{"role": "user", "content": build_prompt(req, inv)}]
    log, verdicts, tokens_in, tokens_out = [], [], 0, 0
    for attempt in range(1 + MAX_CORRECTIONS):
        reply = llm.complete(SYSTEM, messages)
        verdict = verdict_for_reply(reply.text, req.spec, checker, req.expected)
        verdicts.append(verdict)
        tokens_in += reply.input_tokens
        tokens_out += reply.output_tokens
        log.append({"attempt": attempt, "model": reply.model, "reply": reply.text,
                    "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens,
                    "verdict": verdict.outcome, "failed_ids": verdict.failed_ids})
        if verdict.outcome in FINAL:
            break
        messages += [{"role": "assistant", "content": reply.text}, {"role": "user", "content": _feedback(verdict)}]
    path.write_text(json.dumps({
        "request_id": req.id, "requested_model": llm.cfg.model, "system": SYSTEM,
        "first_prompt": messages[0]["content"], "attempts": log}, indent=1), encoding="utf-8")
    return BaselineResult(verdicts[0], verdicts[-1], len(verdicts), tokens_in, tokens_out)
