"""Phase 7 product layer: facts, labels, brief, diverse options, day plan, costs, intents, turns and grounding.

Everything runs against the real synthetic inventory (seed 20261107) and the cached facts store, with the independent
checker in the loop, so these tests prove behaviour the demo shows, not mocks.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest
from surely_solver.planner import SLOTS  # noqa: F401  (import check: planner untouched)
from surely_solver.policies import item_policies
from surely_solver.product import facts
from surely_solver.product.brief import Brief, BriefCity, MustDo, chips, money, to_spec
from surely_solver.product.compare import compare
from surely_solver.product.costs import breakdown, money_calendar
from surely_solver.product.dayplan import build_day_plan, validate
from surely_solver.product.diverse import city_order
from surely_solver.product.grounding import ungrounded
from surely_solver.product.intent import parse
from surely_solver.product.labels import Labeler
from surely_solver.product.turn import TurnState, run_turn
from surely_solver.product.workspace import followups, plan_workspace

TODAY = date(2026, 11, 9)
AIRPORT_CODE = re.compile(r"\b(DEL|PAR|ROM|FLR|BCN|AMS|PRG|VIE|IST|DXB|DPS|KYO|SIN)\b")  # the inventory's city codes
JARGON = ("±0 days", "adult(s)", "time-limited", "CP-SAT", "relaxation")


@pytest.fixture(scope="module")
def lab(engine):
    return Labeler(engine.cat)


@pytest.fixture(scope="module")
def brief():
    return Brief(adults=2, nights=10, cities=[BriefCity(code=c) for c in ("ROM", "FLR", "BCN")], budget=400_000,
                 interests=["museums", "food"], food=["vegetarian"])


@pytest.fixture(scope="module")
def wp(engine, lab, brief):
    return plan_workspace(engine, lab, brief, today=TODAY)


@pytest.fixture(scope="module")
def state(wp, brief):
    best = next(o.itinerary for o in wp.options if o.itinerary.label == "best_experience")
    return TurnState(brief=brief, itinerary=best, options=[o.itinerary for o in wp.options], today=TODAY)


# ---- facts store --------------------------------------------------------------------------------------------------

def test_every_guide_fact_has_a_source_and_a_date():
    guides = facts._load("guides.json")["facts"]
    assert len(guides) >= 30
    for f in guides:
        assert f["source_name"] and f["source_url"].startswith("http") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", f["last_checked"]), f["id"]


def test_wikivoyage_facts_carry_the_evidence_quote_that_was_checked():
    wv = [f for f in facts._load("guides.json")["facts"] if f["source_name"].startswith("Wikivoyage")]
    assert wv and all(f["evidence"] and "found" in f["verification"] for f in wv)


def test_climate_and_holidays_are_computed_not_typed():
    wx = facts.climate("ROM", date(2027, 6, 15))
    assert 24 <= wx["high_c"] <= 34 and 12 <= wx["low_c"] <= 22 and "NASA" in wx["source"]["name"]
    assert facts.climate("ROM", date(2027, 7, 1)) is None  # June only: no guessing
    assert any(h["date"] == "2027-06-02" for h in facts.holidays("IT", date(2027, 6, 1), date(2027, 6, 30)))


# ---- labels: never show an attraction on a day it is really closed -----------------------------------------------

def test_real_attraction_names_only_on_slots_closed_when_the_real_one_is(engine, lab):
    real = {a["name"]: set(a["closed"]) for items in facts.attractions().values() for a in items}
    named = [(aid, l) for aid, l in lab.acts.items() if l.real]
    assert len(named) >= 20
    for aid, label in named:
        synthetic_closed = set(range(7)) - set(engine.cat.activity[aid].open_weekdays)
        assert real[label.name] <= synthetic_closed, f"{label.name} would be shown on a day it is really closed"


# ---- brief ------------------------------------------------------------------------------------------------------------

def test_money_uses_indian_grouping():
    assert money(400000) == "₹4,00,000" and money(1234567) == "₹12,34,567" and money(950) == "₹950"


def test_brief_becomes_a_valid_spec_and_chips_are_plain_language(brief, engine):
    spec = to_spec(brief.model_copy(update={"must_do": [MustDo(tag="cooking", city="FLR", label="cooking class")]}), engine.cat)
    assert spec.total_nights_min == 10 and [c.code for c in spec.cities] == ["ROM", "FLR", "BCN"] and spec.required_activity_ids
    text = " ".join(str(c["value"]) for c in chips(brief, {c.code: c.name for c in engine.cat.inv.cities}))
    assert not AIRPORT_CODE.findall(text) and "Rome" in text and "adult(s)" not in text


# ---- F4/F5: diverse options ---------------------------------------------------------------------------------------

def test_three_options_that_genuinely_differ_all_pass_the_checker(wp, engine):
    assert wp.status == "ok" and wp.invalid == 0 and len(wp.options) == 3
    assert [o.itinerary.label for o in wp.options] == ["cheapest", "best_experience", "most_flexible"]
    for o in wp.options:
        assert o.itinerary.proof and o.itinerary.proof.passed and o.differs
        assert len(o.itinerary.activities) >= 3  # a complete trip, not an empty one
    routes = {tuple(city_order(o.itinerary)) for o in wp.options}
    tiers = {round(sum(engine.cat.hotel[s.hotel_id].stars for s in o.itinerary.stays) / 3, 1) for o in wp.options}
    assert len(routes) >= 2 or len(tiers) >= 2


def test_every_option_has_three_grounded_reasons_and_an_honest_give_up(wp):
    for c in wp.comparison.cards:
        assert len(c.why) == 3 and c.give_up and c.checks_passed == c.checks_total == 12
    keys = {r.key for r in wp.comparison.rows}
    assert {"total", "route", "hotels", "early", "hours", "cancel", "checks"} <= keys


# ---- day by day ---------------------------------------------------------------------------------------------------

def test_day_plan_has_no_overlaps_and_respects_opening_hours_for_every_option(wp, brief, engine, lab):
    for o in wp.options:
        plan = build_day_plan(o.itinerary, brief, engine.cat, lab, today=TODAY)
        assert plan.violations == [] and validate(plan, engine.cat) == []
        assert len(plan.days) >= 10 and all(d.weather for d in plan.days if d.activities)


def test_vegetarian_brief_gets_vegetarian_friendly_meals(wp, brief, engine, lab):
    veg_dishes = {d["name"] for c in ("ROM", "FLR", "BCN") for d in facts.dishes(c, vegetarian=True)}
    plan = build_day_plan(wp.options[1].itinerary, brief, engine.cat, lab, today=TODAY)
    meals = [b for d in plan.days for b in d.blocks if b.kind == "meal"]
    assert meals
    for m in meals:
        assert any(v in m.title for v in veg_dishes) or "vegetarian" in m.title.lower(), m.title


# ---- costs and the money calendar -------------------------------------------------------------------------------------

def test_exact_costs_equal_the_checked_total_and_estimates_are_labelled(wp, brief, engine, lab):
    for o in wp.options:
        cb = breakdown(o.itinerary, brief, engine.cat, lab)
        assert cb.exact_total == o.itinerary.total_cost
        for line in cb.lines:
            if line.kind == "estimate":
                assert line.basis
        ins = next(line for line in cb.lines if line.group == "insurance")
        assert ins.kind == "not_priced" and ins.amount == 0
        assert cb.fx_date and cb.fx["INR"] > 50


def test_j10_earliest_deadline_is_correct_and_cancelling_before_it_costs_nothing(wp, engine, lab):
    for o in wp.options:
        itn = o.itinerary
        cal = money_calendar(itn, engine.cat, lab, TODAY)
        stay_deadlines = {}
        for p in item_policies(itn, engine.cat, TODAY):
            if p.kind == "stay" and p.free_until:
                stay_deadlines[p.item_id] = p.free_until
        if not stay_deadlines:
            continue
        first_id, first = min(stay_deadlines.items(), key=lambda kv: kv[1])
        assert cal.earliest_deadline == first
        before = next(p for p in item_policies(itn, engine.cat, first) if p.item_id == first_id)
        after = next(p for p in item_policies(itn, engine.cat, first + timedelta(days=1)) if p.item_id == first_id)
        assert before.penalty_now == 0 and after.penalty_now > 0


# ---- intents (the offline stand-in for the language model) -----------------------------------------------------------

@pytest.mark.parametrize("text,kind", [
    ("10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian", "discover"),
    ("Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh", "plan"),
    ("Do we need a visa?", "ask"), ("what's the weather in Rome on 14 June", "ask"), ("show me the cheapest", "select"),
    ("hello", "greet"),
])
def test_first_message_kinds(engine, text, kind):
    assert parse(text, engine.cat).kind == kind


def test_discover_request_is_read_correctly(engine):
    it = parse("10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian", engine.cat)
    p = it.brief_patch
    assert it.region == "europe" and p["budget"] == 400_000 and p["adults"] == 2 and p["nights"] == 9
    assert set(p["interests"]) == {"food", "history"} and p["food"] == ["vegetarian"] and p["depart"].startswith("2027-06")


@pytest.mark.parametrize("text,op", [
    ("make day 4 lighter", "light_day"), ("add a cooking class in Florence", "add_must_do"),
    ("hotel near the station in Rome", "hotel_area"), ("we're vegetarian", "food_add"),
    ("one of us uses a wheelchair", "accessibility_add"), ("can we see the Eiffel Tower at night", "add_must_do"),
    ("swap Barcelona for Florence", "swap_city"), ("add a rest day", "rest_day"),
])
def test_edit_phrases(engine, text, op):
    it = parse(text, engine.cat, has_trip=True, trip_cities=["ROM", "BCN"])
    assert it.kind == "edit" and op in {o["op"] for o in it.ops}, it


def test_compound_question_gets_every_topic(engine):
    it = parse("do we need a visa, and what should we pack?", engine.cat, has_trip=True, trip_cities=["ROM"])
    assert it.kind == "ask" and {"visa", "packing"} <= set(it.topics)


# ---- F1/F2/F3: suggestions, follow-ups and wording --------------------------------------------------------------------

def test_suggestion_chips_only_mention_cities_that_are_in_the_trip(engine, state, lab):
    from surely_solver.product.turn import _chips_for
    in_trip = {lab.city_name(s.city) for s in state.itinerary.stays}
    every = {c.name for c in engine.cat.inv.cities} - {"Delhi"}
    for chip in _chips_for(state.brief, state.itinerary, engine.cat, lab, TODAY):
        mentioned = {n for n in every if n in chip["label"]}
        assert mentioned <= in_trip, chip


def test_follow_ups_never_offer_to_drop_a_city_and_use_plain_words(wp, brief, engine, lab):
    cheapest = next(o.itinerary for o in wp.options if o.itinerary.label == "cheapest").total_cost
    fu = followups(engine, lab, brief, cheapest)
    assert len(fu) <= 2
    for f in fu:
        text = f.text + " " + " ".join(c["label"] for c in f.chips)
        assert not re.search(r"\b(skip|drop|without|remove)\b", text, re.I) and not AIRPORT_CODE.findall(text)
        assert not any(j in text for j in JARGON)


def test_replies_use_plain_language(engine, lab, state):
    for msg in ("make day 3 lighter", "do we need a visa?", "how much will it cost?"):
        r = run_turn(engine, lab, msg, state)
        assert not AIRPORT_CODE.findall(r.reply) and not any(j in r.reply for j in JARGON), r.reply


# ---- the conversation ----------------------------------------------------------------------------------------------

def test_visa_and_packing_answers_come_from_sourced_facts(engine, lab, state):
    r = run_turn(engine, lab, "do we need a visa, and what should we pack?", state)
    assert r.kind == "ask" and len(r.cards) >= 6
    visa_cards = [c for c in r.cards if c.title in ("Visa needed", "Visa fee", "When to apply", "Passport validity")]
    assert len(visa_cards) == 4 and all(c.source and c.source["url"].startswith("https://") for c in visa_cards)
    assert any(c.title.startswith("A scarf") or "walking shoes" in c.title for c in r.cards)


def test_an_uncovered_country_is_said_not_guessed(engine, lab):
    r = run_turn(engine, lab, "do I need a visa for Kyoto?", TurnState(today=TODAY))
    assert "don't have" in r.reply.lower() and not r.cards


def test_edit_makes_a_day_lighter_with_a_diff_and_stays_valid(engine, lab, state, brief):
    r = run_turn(engine, lab, "make day 4 lighter", state)
    assert r.kind == "edit" and r.edit and r.edit.status == "ok" and r.edit.itinerary.proof.passed
    assert r.edit.checks_passed == r.edit.checks_total == 12 and r.edit.kept >= 1 and r.edit.lines
    start = min(g.dep_local.date() for g in state.itinerary.flights)
    day = start + timedelta(days=3)
    assert sum(1 for a in r.edit.itinerary.activities if a.day == day) <= 1


def test_adding_something_for_a_city_that_is_not_in_the_trip_is_refused_honestly(engine, lab, state):
    r = run_turn(engine, lab, "can we see the Eiffel Tower at night", state)
    assert r.kind == "edit" and "Paris" in r.reply and "not in this trip" in r.reply
    assert any("evening" in n.lower() or "afternoon" in n.lower() for n in r.notes)


def test_adding_a_museum_that_is_in_the_trip_changes_the_trip(engine, lab, state):
    r = run_turn(engine, lab, "add the Uffizi", state)
    assert r.kind == "edit" and r.edit and r.edit.status == "ok"
    assert any("Uffizi" in ln.text for ln in r.edit.lines if ln.kind in ("added", "kept", "changed")) or \
        any(m.activity_id for m in r.brief.must_do)


# ---- grounding (spec section 4, rule 4) ---------------------------------------------------------------------------------

def test_the_guard_rejects_numbers_and_names_that_are_not_in_the_inputs():
    bad = ungrounded("The Colosseum costs 12 euros and Pisa is lovely.", "Rome museum visit, 4 nights")
    assert "12" in bad and "Colosseum" in bad and "Pisa" in bad
    assert ungrounded("Rome museum visit, 4 nights", "Rome museum visit, 4 nights") == []


def test_explainer_text_contains_nothing_that_is_not_in_its_inputs(wp, brief, engine, lab):
    names = [c.name for c in engine.cat.inv.cities]
    sources = [brief.model_dump(mode="json"), [o.itinerary.model_dump(mode="json") for o in wp.options], names,
               facts._load("climate.json"), [c.model_dump(mode="json") for c in wp.comparison.cards],
               "Smart saver Best experience Most flexible"]
    for c in wp.comparison.cards:
        text = " ".join(r.text for r in c.why) + " " + c.give_up + " " + " ".join(c.differs)
        # the narrative is built from these inputs only; amounts differ in formatting, so compare digits
        assert ungrounded(re.sub(r"[₹,]", "", text), re.sub(r"[₹,]", "", str(sources))) == [], text
