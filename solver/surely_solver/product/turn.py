"""One conversational turn: Intent -> tool -> reply.

The reply text is composed here from tool results (solver, checker, inventory) and the sourced facts store, never
free-written, so it cannot state a number, time, price, rule or fact that did not come from one of those (spec
section 4). A real language model only picks the Intent (in the gateway); with no model, `intent.parse` does.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.engine import Engine
from surely_solver.product import facts
from surely_solver.product.brief import (TAG_WORDS, Brief, BriefCity, MustDo, apply_patch, chips, money)
from surely_solver.product.bygo import before_you_go
from surely_solver.product.compare import compare
from surely_solver.product.costs import breakdown, money_calendar
from surely_solver.product.dayplan import build_day_plan
from surely_solver.product.discover import Idea, discover
from surely_solver.product.edits import EditResult, apply_brief_change
from surely_solver.product.intent import Intent, _ask_topics, attraction_index, parse
from surely_solver.product.labels import Labeler

FACT_TOPICS = {"visa": ["entry_visa"], "insurance": ["insurance"], "money": ["money"], "connectivity": ["connectivity"],
               "transport": ["transport"], "food": ["food"], "safety": ["safety"]}
OPTION_NAMES = {"cheapest": "Smart saver", "best_experience": "Best experience", "most_flexible": "Most flexible"}
DEFAULT_PER_TRAVELLER_NIGHT = 18_000  # planning assumption for a default budget (A-P7-5)
DEFAULT_PER_TRAVELLER_BASE = 60_000


class TurnState(BaseModel):
    brief: Brief | None = None
    itinerary: Itinerary | None = None
    options: list[Itinerary] = []
    today: date


class FactCard(BaseModel):
    title: str
    text: str
    source: dict[str, str] | None = None


class TurnResult(BaseModel):
    reply: str
    kind: str
    source: str = "rules"
    actions: list[dict[str, Any]] = []
    cards: list[FactCard] = []
    chips: list[dict[str, Any]] = []
    notes: list[str] = []
    edit: EditResult | None = None
    ideas: list[Idea] | None = None
    brief: Brief | None = None


# ---- helpers -------------------------------------------------------------------------------------------------

def trip_start(itn: Itinerary | None, brief: Brief | None) -> date:
    if itn and itn.flights:
        return min(g.dep_local.date() for g in itn.flights)
    return brief.depart if brief else date(2027, 6, 10)


def summarise(brief: Brief, names: dict[str, str]) -> str:
    bits = [f"{brief.adults} adult{'s' if brief.adults != 1 else ''}" + (f" and {brief.children} child{'ren' if brief.children != 1 else ''}" if brief.children else "")]
    cs = [names.get(c.code, c.code) for c in brief.cities]
    if cs:
        bits.append((", ".join(cs[:-1]) + " and " + cs[-1]) if len(cs) > 1 else cs[0])
    bits.append(f"{brief.nights} nights from {brief.depart.day} {brief.depart:%b}")
    bits.append(f"about {money(brief.budget)}")
    if brief.food:
        bits.append(", ".join(f.replace("_", " ") for f in brief.food) + " meals")
    return ", ".join(bits)


def new_brief(patch: dict[str, Any], cat, base: Brief | None = None) -> Brief:
    """Brief from an intent's patch, with openly assumed defaults for whatever was not said."""
    data: dict[str, Any] = (base.model_dump(mode="json") if base else {})
    assumed: list[str] = list(data.get("assumed", []))
    patch = dict(patch)
    codes = {c.code for c in cat.inv.cities}
    if "cities" in patch:
        origin = patch.get("origin") or data.get("origin", "DEL")
        patch["cities"] = [c for c in patch["cities"] if c["code"] in codes and c["code"] != origin]
    data.update(patch)
    ncities = max(1, len(data.get("cities", [])))
    travellers = data.get("adults", 2) + data.get("children", 0)
    if base is None:
        if "origin" not in patch:
            assumed.append("origin")
        if "depart" not in patch:
            assumed.append("dates")
        if "adults" not in patch:
            assumed.append("travellers")
        if "nights" not in patch:
            data["nights"] = max(4, min(14, 3 * ncities))
            assumed.append("dates") if "dates" not in assumed else None
        if "budget" not in patch:
            data["budget"] = travellers * (DEFAULT_PER_TRAVELLER_BASE + DEFAULT_PER_TRAVELLER_NIGHT * data["nights"])
            assumed.append("budget")
        if "min_stars" not in patch:
            assumed.append("hotels")
    elif "budget" in patch or "nights" in patch:
        assumed = [a for a in assumed if a not in ("budget",) or "budget" not in patch]
    data["assumed"] = sorted(set(assumed))
    return Brief.model_validate(data)


def _chips_for(brief: Brief | None, itn: Itinerary | None, cat, lab: Labeler, today: date, country_note: bool = True) -> list[dict[str, Any]]:
    """Quick replies built from the CURRENT trip, so Surely never suggests a city or change the trip does not have (F1)."""
    if brief is None or itn is None:
        return [{"label": "10 days in Europe in June, food and history, ₹4 lakh for two", "send": "10 days in Europe in June, food and history, ₹4 lakh for two"},
                {"label": "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh", "send": "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food"}]
    out: list[dict[str, Any]] = []
    plan = build_day_plan(itn, brief, cat, lab, today=today)
    busy = max(plan.days, key=lambda d: (d.activities, -d.day_no), default=None)
    if busy and busy.activities >= 2:
        out.append({"label": f"Make day {busy.day_no} lighter", "send": f"Make day {busy.day_no} lighter"})
    in_trip = [s.city for s in sorted(itn.stays, key=lambda s: s.check_in)]
    for c in in_trip:
        if any(a.tag == "cooking" for a in cat.activities_by_city.get(c, [])) and not any(m.tag == "cooking" for m in brief.must_do):
            out.append({"label": f"Add a cooking class in {lab.city_name(c)}", "send": f"Add a cooking class in {lab.city_name(c)}"})
            break
    if in_trip and not brief.hotel_areas:
        out.append({"label": f"Hotel near the station in {lab.city_name(in_trip[0])}", "send": f"Hotel near the station in {lab.city_name(in_trip[0])}"})
    if "vegetarian" not in brief.food:
        out.append({"label": "We're vegetarian", "send": "We're vegetarian"})
    countries = {cat.city[c].country for c in in_trip}
    if any(facts.has_guide(c) for c in countries):
        out.append({"label": "Do we need a visa?", "send": "Do we need a visa?"})
        out.append({"label": "What should we pack?", "send": "What should we pack?"})
    return out[:6]


# ---- edits ---------------------------------------------------------------------------------------------------

def apply_ops(brief: Brief, intent: Intent, itn: Itinerary | None, cat, lab: Labeler, today: date) -> tuple[Brief | None, list[str]]:
    """Intent ops/patch -> the proposed Brief. Returns (brief or None, problems told to the traveller)."""
    problems: list[str] = []
    names = {c.code: c.name for c in cat.inv.cities}
    cur = brief
    if intent.brief_patch:
        patch = dict(intent.brief_patch)
        if "cities" in patch:
            patch["cities"] = [BriefCity(**c).model_dump() for c in patch["cities"] if c["code"] in names]
        cur = apply_patch(cur, patch)
    in_trip = cur.city_codes()
    start = trip_start(itn, cur)
    for op in intent.ops:
        kind = op["op"]
        if kind == "swap_city":
            if op["from"] not in in_trip:
                problems.append(f"{names.get(op['from'], op['from'])} is not in this trip, so there is nothing to swap.")
                continue
            cur = cur.model_copy(update={"cities": [BriefCity(code=op["to"], must=c.must) if c.code == op["from"] else c for c in cur.cities]})
        elif kind == "nights_delta":
            nights = cur.nights + int(op["delta"])
            if nights < max(1, len(cur.cities)):
                problems.append(f"A trip to {len(cur.cities)} cities needs at least {len(cur.cities)} nights.")
                continue
            cur = cur.model_copy(update={"nights": nights})
        elif kind == "remove_city":
            if op["city"] not in in_trip or len(in_trip) == 1:
                problems.append("I can't remove that city: it is not in the trip, or it is the only one.")
                continue
            cur = cur.model_copy(update={"cities": [c for c in cur.cities if c.code != op["city"]]})
        elif kind == "add_city":
            if op["city"] not in in_trip:
                cur = cur.model_copy(update={"cities": [*cur.cities, BriefCity(code=op["city"])]})
        elif kind == "add_must_do":
            city, tag, name = op.get("city"), op.get("tag"), op.get("name")
            if name:
                aid = next((a for a, label in lab.acts.items() if label.name == name and cat.activity[a].city in in_trip), None)
                disp_city = cat.activity[aid].city if aid else city
                if aid is None:
                    problems.append(f"{name} is in {names.get(city or '', 'another city')}, which is not in this trip. "
                                    f"Say \"add {names.get(city or '', 'that city')}\" if you want to add the city.")
                    continue
                cur = cur.model_copy(update={"must_do": [*cur.must_do, MustDo(activity_id=aid, city=disp_city, label=name)]})
            elif tag:
                if city and city not in in_trip:
                    problems.append(f"{names.get(city, city)} is not in this trip.")
                    continue
                label = f"{TAG_WORDS.get(tag, tag)}" + (f" in {names[city]}" if city else "")
                if not any(m.tag == tag and m.city == city for m in cur.must_do):
                    cur = cur.model_copy(update={"must_do": [*cur.must_do, MustDo(tag=tag, city=city, label=label)]})
        elif kind == "hotel_area":
            targets = [op["city"]] if op.get("city") in in_trip else list(in_trip)
            cur = cur.model_copy(update={"hotel_areas": {**cur.hotel_areas, **{c: op["area"] for c in targets}}})
        elif kind in ("light_day", "rest_day"):
            n = op.get("n")
            if n is None and itn is not None:
                plan = build_day_plan(itn, cur, cat, lab, today=today)
                busy = max(plan.days, key=lambda d: (d.activities, -d.day_no), default=None)
                n = busy.day_no if busy and busy.activities else None
            if n is None:
                problems.append("Tell me which day, for example \"make day 4 lighter\".")
                continue
            d = start + timedelta(days=n - 1)
            key, other = ("light_days", "rest_days") if kind == "light_day" else ("rest_days", "light_days")
            cur = cur.model_copy(update={key: sorted({*getattr(cur, key), d}), other: [x for x in getattr(cur, other) if x != d]})
        elif kind == "food_add":
            cur = cur.model_copy(update={"food": sorted({*cur.food, *op["value"]})})
        elif kind == "accessibility_add":
            cur = cur.model_copy(update={"accessibility": sorted({*cur.accessibility, *op["value"]})})
    return (cur if cur != brief else None), problems


def _needs_resolve(old: Brief, new: Brief) -> bool:
    """Food needs and accessibility notes change meals and the pack, not the solver's problem."""
    skip = {"food", "accessibility", "assumed", "budget_per_person"}
    return any(getattr(old, f) != getattr(new, f) for f in Brief.model_fields if f not in skip)


# ---- answers from the facts store ------------------------------------------------------------------------------

def _countries_for(city: str | None, brief: Brief | None, itn: Itinerary | None, cat) -> list[str]:
    if city and city in cat.city:
        return [cat.city[city].country]
    if itn:
        return list(dict.fromkeys(cat.city[s.city].country for s in sorted(itn.stays, key=lambda s: s.check_in)))
    if brief:
        return list(dict.fromkeys(cat.city[c.code].country for c in brief.cities if c.code in cat.city))
    return []


def _fact_answer(intent: Intent, st: TurnState, engine: Engine, lab: Labeler) -> TurnResult:
    cat, topic, brief, itn = engine.cat, intent.topic, st.brief, st.itinerary
    countries = _countries_for(intent.city, brief, itn, cat)
    if topic in FACT_TOPICS:
        if not countries:
            return TurnResult(reply="Tell me the destination (for example \"do I need a visa for Italy?\") or plan a trip first, and I will answer from my sourced notes.", kind="ask")
        cards: list[FactCard] = []
        missing: list[str] = []
        for cc in countries:
            if not facts.has_guide(cc):
                missing.append(cc)
                continue
            cities = [c for c in ([intent.city] if intent.city else [s.city for s in itn.stays] if itn else [c.code for c in brief.cities] if brief else []) if c and c in cat.city and cat.city[c].country == cc]
            scopes = [cc, *dict.fromkeys(cities)] + (["SCHENGEN"] if topic in ("visa", "insurance") else [])
            for sec in FACT_TOPICS[topic]:
                for f in facts.guide_facts(scopes, sec):
                    cards.append(FactCard(title=f["title"], text=f["text"], source=facts.source_of(f)))
            if topic == "food":
                for c in dict.fromkeys(cities):
                    for d in facts.dishes(c, vegetarian="vegetarian" in (brief.food if brief else [])):
                        cards.append(FactCard(title=f"{lab.city_name(c)}: {d['name']}", text="Usually vegetarian: confirm the ingredients." if d["vegetarian_as_usually_made"] else "Not vegetarian.", source=facts.source_of(d)))
        seen: set[str] = set()
        cards = [c for c in cards if not (c.title + c.text in seen or seen.add(c.title + c.text))]
        if not cards:
            miss = ", ".join(missing)
            return TurnResult(reply=("I don't have sourced notes on that for this destination yet" + (f" ({miss})" if miss else "") + ". "
                                     "I would rather say so than guess; please check the official government pages."), kind="ask")
        lead = {"visa": "Here is what the official sources say for an Indian passport (rules change: confirm on the official site before you apply).",
                "insurance": "Here is what the official source says about insurance.",
                "money": "Here are my sourced notes on money.", "connectivity": "Here are my sourced notes on phones and power.",
                "transport": "Here are my sourced notes on getting around.", "food": "Here is what my sources say about food.",
                "safety": "Here are my sourced notes on staying safe."}[topic]
        return TurnResult(reply=lead, kind="ask", cards=cards[:8])
    if topic == "weather":
        m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?june|june\s+(\d{1,2})", intent.text.lower())
        if intent.city and m:
            day = date(2027, 6, int(m.group(1) or m.group(2)))
            wx = facts.climate(intent.city, day)
            if wx:
                return TurnResult(kind="ask", reply=f"On {day.day} June, {lab.city_name(intent.city)} is usually {round(wx['low_c'])} to {round(wx['high_c'])}°C with rain on about {wx['rainy_days_pct']}% of days. This is the usual weather (2015 to 2024), not a forecast.",
                                  cards=[FactCard(title="Source", text=wx["source"]["name"], source=wx["source"])])
        if itn:
            by = before_you_go(itn, brief or Brief(), cat, lab)
            cards = [FactCard(title=f"{w.name} ({w.nights})", text=f"Usually {round(w.low_c)} to {round(w.high_c)}°C; rain on about {w.rainy_days_pct}% of days.", source=by.weather_source) for w in by.weather]
            return TurnResult(kind="ask", reply="Here is the usual weather for your dates. It is what is typical (2015 to 2024), not a forecast.", cards=cards)
        return TurnResult(kind="ask", reply="Tell me the city and date (for example \"weather in Rome on 14 June\") and I will tell you what is usual.")
    if topic in ("packing", "holidays", "costs", "cancellation", "day", "explain", "phrases", "accessibility") and itn is None and topic not in ("phrases", "accessibility"):
        return TurnResult(kind="ask", reply="Plan a trip first and I will answer that for your exact dates and cities.", chips=_chips_for(None, None, cat, lab, st.today))
    if topic == "accessibility":
        return TurnResult(kind="ask", reply=("I have noted this. Surely's synthetic hotels and activities carry no step-free or wheelchair information, "
                                             "and my sourced notes do not cover accessibility, so I cannot confirm any place is accessible. Please ask each hotel and venue directly."))
    if topic == "packing":
        by = before_you_go(itn, brief or Brief(), cat, lab)
        return TurnResult(kind="ask", reply="Here is a packing list built from your dates, the usual weather and your plans.",
                          cards=[FactCard(title=p.item, text=p.reason, source=p.source) for p in by.packing])
    if topic == "holidays":
        by = before_you_go(itn, brief or Brief(), cat, lab)
        cards = [FactCard(title=f"{c.date.day} {c.date:%b}: {c.name} ({c.country})", text=c.note, source=c.source) for c in by.closures]
        idx = attraction_index()
        asked = next(((disp, city) for key, (disp, city) in idx.items()
                      if re.search(rf"(?<![a-zà-ÿ]){re.escape(key)}", intent.text.lower())), None)
        if asked:
            att = next(a for a in facts.attractions(asked[1]) if a["name"] == asked[0])
            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            closed = ", ".join(days[i] for i in att["closed"]) or "no regular weekly closing day"
            cards.insert(0, FactCard(title=att["name"], text=f"Usually closed: {closed}. Hours change, so confirm before you go.", source={"name": att["src"], "url": att["url"]}))
        if not cards:
            return TurnResult(kind="ask", reply="I found no public holidays on your trip dates in my sourced list, and I have no opening-day data for the place you mean. Check the venue's official site.")
        return TurnResult(kind="ask", reply="Here is what I know about closures on your dates.", cards=cards)
    if topic == "phrases":
        out: list[FactCard] = []
        for cc in countries or ["IT", "FR", "ES"]:
            p = facts.phrases(cc)
            if p:
                out += [FactCard(title=f"{p['language']}: {x['english']}", text=x["local"], source={"name": p["source_name"], "url": p["source_url"], "licence": p["licence"], "checked": p["last_checked"]}) for x in p["phrases"]]
        return TurnResult(kind="ask", reply="Useful phrases, each checked against the phrasebook source.", cards=out[:12])
    assert itn is not None and brief is not None
    if topic == "costs":
        cb = breakdown(itn, brief, cat, lab)
        cards = [FactCard(title=f"{k.title()}: {money(v)}", text="") for k, v in cb.by_group.items() if v]
        return TurnResult(kind="ask", cards=cards, reply=(f"The bookable total is {money(cb.exact_total)} against your {money(cb.budget)} budget ({money(cb.headroom)} to spare). "
                                                         f"Estimated extras (food, local transport, visa fees, SIM) add about {money(cb.estimate_total)}, so the likely total is about {money(cb.likely_total)}. Estimates are labelled with their basis in the Costs tab."))
    if topic == "cancellation":
        cal = money_calendar(itn, cat, lab, st.today)
        return TurnResult(kind="ask", reply=cal.summary, cards=[FactCard(title=f"{e.date.day} {e.date:%b}", text=e.text) for e in cal.events[:8]])
    if topic == "day":
        plan = build_day_plan(itn, brief, cat, lab, today=st.today)
        day = next((d for d in plan.days if d.day_no == (intent.day or 1)), None)
        if not day:
            return TurnResult(kind="ask", reply=f"The trip has {len(plan.days)} days; tell me one of them.")
        return TurnResult(kind="ask", reply=f"{day.title} ({day.date.day} {day.date:%b}):",
                          cards=[FactCard(title=f"{b.start:%H:%M} {b.title}", text=b.detail) for b in day.blocks if b.kind != "free"])
    if topic == "explain":
        opts = [(o, []) for o in st.options] or [(itn, [])]
        cmp_ = compare(opts, brief, cat, lab, today=st.today)
        return TurnResult(kind="ask", reply="Here is how the options differ.", cards=[FactCard(title=f"{c.title}: {money(c.total)}", text=" · ".join(r.text for r in c.why) + f" — {c.give_up}") for c in cmp_.cards])
    return TurnResult(kind="ask", reply="I'm not sure what to look up. Try \"do we need a visa?\" or \"what should we pack?\".")


# ---- the turn ------------------------------------------------------------------------------------------------------

def run_turn(engine: Engine, lab: Labeler, message: str, st: TurnState, *, intent: Intent | None = None) -> TurnResult:
    cat = engine.cat
    names = {c.code: c.name for c in cat.inv.cities}
    trip_cities = [s.city for s in st.itinerary.stays] if st.itinerary else (st.brief.city_codes() if st.brief else [])
    it = intent or parse(message, cat, has_trip=st.itinerary is not None, trip_cities=trip_cities)
    src = it.source
    sug = lambda: _chips_for(st.brief, st.itinerary, cat, lab, st.today)  # noqa: E731

    if it.kind == "greet":
        return TurnResult(kind="greet", source=src, reply="Hello! Tell me about your trip in your own words, or try one of these.", chips=sug())
    if it.kind == "plan":
        b = new_brief(it.brief_patch, cat)
        if not b.cities:
            it = it.model_copy(update={"kind": "discover"})
        else:
            said = [a for a in ("origin", "dates", "travellers", "budget", "hotels") if a in b.assumed]
            asm = ""
            if said:
                labels = {"origin": "flying from Delhi", "dates": f"leaving {b.depart.day} {b.depart:%b} {b.depart.year}", "travellers": "2 adults",
                          "budget": f"a budget of about {money(b.budget)}", "hotels": f"hotels of {b.min_stars}★ or better"}
                asm = " I assumed: " + ", ".join(labels[a] for a in said) + ". You can change any of these in the Trip Brief."
            return TurnResult(kind="plan", source=src, brief=b, notes=it.notes, actions=[{"type": "plan", "brief": b.model_dump(mode="json")}],
                              reply=f"Got it: {summarise(b, names)}.{asm} Planning now: I'll build three genuinely different trips and check each against all 12 rules.")
    if it.kind == "discover":
        b = new_brief(it.brief_patch, cat)
        ideas = discover(engine, b, it.region, lab)
        if not ideas:
            return TurnResult(kind="discover", source=src, brief=b, reply="I couldn't find a combination that fits that budget. Try a larger budget or fewer nights, or name the cities you like.")
        return TurnResult(kind="discover", source=src, brief=b, ideas=ideas, notes=it.notes,
                          actions=[{"type": "ideas"}], reply=f"Here are {len(ideas)} ideas for {b.nights} nights, each priced from a real valid plan. Pick one and I will build the full trip.")
    if it.kind == "select":
        label = it.option or "best_experience"
        match = next((o for o in st.options if o.label == label), None)
        if not match:
            return TurnResult(kind="select", source=src, reply="There is no such option yet. Describe your trip first and I will plan three options.")
        return TurnResult(kind="select", source=src, actions=[{"type": "select", "label": label}],
                          reply=f"Opened {OPTION_NAMES.get(label, label)}: {money(match.total_cost)}. The day-by-day plan, map, costs and checks are in the tabs.")
    if it.kind == "book":
        return TurnResult(kind="book", source=src, actions=[{"type": "open_tab", "tab": "bookings"}],
                          reply="Opening Bookings. Nothing is booked without your approval: you approve the hold, then the booking, each with its own one-time token. Everything here is simulated.")
    if it.kind == "ask":
        # a model may name one topic of a compound question: add the others the words clearly ask about
        topics = list(dict.fromkeys([*(it.topics or [it.topic]), *_ask_topics(message.lower())]))
        parts = [_fact_answer(it.model_copy(update={"topic": t}), st, engine, lab) for t in topics if t]
        r = parts[0].model_copy(update={"reply": " ".join(p.reply for p in parts), "cards": [c for p in parts for c in p.cards]})
        return r.model_copy(update={"source": src, "notes": r.notes + it.notes, "chips": r.chips or sug()})
    if it.kind == "edit":
        if st.brief is None:
            return TurnResult(kind="edit", source=src, reply="Let's plan a trip first, then I can change it. Describe it in your own words.", chips=sug())
        new_b, problems = apply_ops(st.brief, it, st.itinerary, cat, lab, st.today)
        if new_b is None:
            return TurnResult(kind="edit", source=src, notes=it.notes, reply=" ".join(problems) or "That is already how the trip is set up.", chips=sug())
        if not _needs_resolve(st.brief, new_b):  # food needs and accessibility notes: no re-solve, richer day plan
            what = ", ".join(f.replace("_", " ") for f in new_b.food) if new_b.food != st.brief.food else "your accessibility needs"
            tail = (" Meals will favour vegetarian dishes." if "vegetarian" in new_b.food else "")
            return TurnResult(kind="edit", source=src, brief=new_b, notes=it.notes + problems, actions=[{"type": "set_brief", "brief": new_b.model_dump(mode="json")}],
                              reply=f"Noted: {what}. The trip itself does not change.{tail}" + (" " + " ".join(it.notes) if it.notes else ""), chips=sug())
        res = apply_brief_change(engine, new_b, st.itinerary, today=st.today, lab=lab)
        if res.status != "ok" or res.itinerary is None:
            fix_chips = [{"label": f["label"], "patch": f["patch"]} for f in res.fixes]
            tail = " Tap a fix below to try it." if fix_chips else " Try other dates, cities or a higher budget."
            return TurnResult(kind="edit", source=src, edit=res, notes=it.notes + problems, chips=fix_chips or sug(),
                              reply=f"{res.note}{tail}" + (" " + " ".join(problems) if problems else ""))
        delta = res.delta
        move = f"{money(abs(delta))} {'more' if delta > 0 else 'less'}" if delta else "the same price"
        return TurnResult(kind="edit", source=src, edit=res, brief=new_b, notes=it.notes + problems, chips=sug(),
                          actions=[{"type": "propose_edit"}],
                          reply=(f"Here is the change. Kept {res.kept} items, changed {res.changed}, added {res.added}, removed {res.removed}; "
                                 f"the trip becomes {money(res.cost_after)} ({move}), and all {res.checks_total} hard rules still pass. Apply it?")
                          + (" " + " ".join(it.notes + problems) if it.notes or problems else ""))
    if it.notes:  # understood, but cannot be done (a date outside the inventory, for example): say why
        return TurnResult(kind="unknown", source=src, chips=sug(), reply=" ".join(it.notes))
    return TurnResult(kind="unknown", source=src, chips=sug(), notes=it.notes,
                      reply="I didn't quite catch that. Describe a trip (\"Rome and Florence, 6 nights, 2 adults, ₹3 lakh\"), change it (\"make day 3 lighter\"), or ask something (\"do we need a visa?\").")
