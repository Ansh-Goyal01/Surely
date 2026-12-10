"""Scoring: every system's answer is judged by the independent checker, never by the system itself."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from surely_checker import Checker
from surely_models import Itinerary, TripSpec

Outcome = Literal["valid", "correct_infeasible", "invalid", "wrong_infeasible", "no_answer"]
OUTCOMES: tuple[Outcome, ...] = ("valid", "correct_infeasible", "invalid", "wrong_infeasible", "no_answer")


@dataclass
class Verdict:
    outcome: Outcome
    failed_ids: list[str] = field(default_factory=list)
    detail: str = ""


def verdict_for_plan(checker: Checker, itn: Itinerary, spec: TripSpec) -> Verdict:
    card = checker.check(itn, spec)
    if card.passed:
        return Verdict("valid")
    details = "; ".join(f"{c.id}: {c.detail}" for c in card.checks if not c.passed)
    return Verdict("invalid", card.failed_ids, details)


def verdict_for_declared_infeasible(expected: str, reason: str = "") -> Verdict:
    return Verdict("correct_infeasible" if expected == "infeasible" else "wrong_infeasible", [], reason)


def extract_json(text: str) -> dict | None:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def verdict_for_reply(text: str, spec: TripSpec, checker: Checker, expected: str) -> Verdict:
    """Judge a raw LLM reply: parse, schema-validate, then run the independent checker."""
    data = extract_json(text)
    if data is None:
        return Verdict("invalid", ["SCHEMA"], "reply is not a JSON object")
    if data.get("infeasible") is True:
        return verdict_for_declared_infeasible(expected, str(data.get("reason", "")))
    try:
        itn = Itinerary.model_validate(data)
    except Exception as exc:  # pydantic ValidationError: the LLM broke the output schema
        return Verdict("invalid", ["SCHEMA"], f"output does not match the Itinerary schema: {str(exc)[:200]}")
    return verdict_for_plan(checker, itn, spec)


def counts(verdicts: list[Verdict]) -> dict[str, int]:
    out = {o: 0 for o in OUTCOMES}
    for v in verdicts:
        out[v.outcome] += 1
    return out


def violations_by_constraint(verdicts: list[Verdict]) -> dict[str, int]:
    """For each constraint ID, in how many requests did the system violate it."""
    out: dict[str, int] = {}
    for v in verdicts:
        for cid in set(v.failed_ids):
            out[cid] = out.get(cid, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (kv[0][0] != "H", len(kv[0]), kv[0])))
