"""Language -> Intent. The LLM (or, offline, these rules) only TRANSLATES; code computes every number and fact.

`parse` is the deterministic stand-in for the language model and the fallback whenever the model is unreachable,
rate-limited or returns something invalid. `validate` accepts an Intent produced by a real model, so both paths run
through the same schema and the same executor (`turn.py`).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from surely_solver.product import facts

Kind = Literal["plan", "discover", "edit", "ask", "select", "book", "greet", "unknown"]
Topic = Literal["visa", "insurance", "weather", "packing", "holidays", "money", "connectivity", "transport", "food",
                "safety", "phrases", "costs", "cancellation", "day", "explain", "accessibility"]
OPS = {"set", "add_city", "remove_city", "swap_city", "add_must_do", "hotel_area", "light_day", "rest_day", "food_add",
       "accessibility_add", "set_pace", "undo_day_limits"}
INTERESTS = {"museum": "museums", "art": "museums", "food": "food", "foodie": "food", "eat": "food", "history": "history",
             "historic": "history", "architecture": "architecture", "nightlife": "nightlife", "beach": "beaches",
             "temple": "temples", "nature": "nature", "shopping": "shopping", "cooking": "cooking", "cook": "cooking"}
TAGS = {"cooking": "cooking", "museum": "museums", "food": "food", "history": "history", "architecture": "architecture",
        "nightlife": "nightlife", "beach": "beaches", "shopping": "shopping", "temple": "temples", "nature": "nature"}
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}
AREAS = (("near_transport", r"\b(near|close to|next to|by|around)\s+(the\s+)?(train\s+|railway\s+|metro\s+)?(station|metro|transport|termini)\b"),
         ("quiet", r"\b(quiet|peaceful|calm|away from the (crowds|centre|center))\b"),
         ("central", r"\b(central|city cent(re|er)|downtown|in the heart|old town)\b"))
TOPICS: list[tuple[str, str]] = [
    ("visa", r"\bvisas?\b|entry requirement|passport|immigration|schengen|\betias\b|\bees\b"),
    ("insurance", r"insurance"),
    ("packing", r"\bpack(ing)?\b|what (should|do) (i|we) (bring|wear|take)|\bbring\b|what to wear|clothes|luggage"),
    ("weather", r"weather|temperature|\brain|\bhot\b|\bcold\b|\bwarm\b|climate|humid|\bsunny\b"),
    ("holidays", r"holiday|closed|closure|\bopen(s|ing)?\b.*\b(on|at|hours)\b|festival|strike"),
    ("cancellation", r"cancel|refund|deadline|penalt|free cancellation"),
    ("connectivity", r"\bsim\b|esim|internet|wi-?fi|\bplug|adapter|voltage|socket|charger|roaming"),
    ("money", r"currency|\beuros?\b|\btip(s|ping)?\b|\bcards?\b|\batm|\bcash\b|exchange rate|\bconvert"),
    ("transport", r"metro|\bbus(es)?\b|\btaxis?\b|\btrain|airport|get around|public transport|transit|from the airport"),
    ("safety", r"\bsafe\b|safety|scam|pickpocket|emergency|police|crime|dangerous|ambulance"),
    ("phrases", r"phrase|language|how do (i|you) say|translate|speak"),
    ("accessibility", r"wheelchair|step-free|accessib|mobility|disabled"),
    ("food", r"\beat\b|\bfood\b|restaurant|\bdish|cuisine|\blunch\b|\bdinner\b|local specialit"),
    ("costs", r"how much|\bcosts?\b|\bprice|total|breakdown|expensive|afford"),
    ("explain", r"\bwhy\b|explain|difference|compare|which (option|one)|recommend"),
]
QUESTION_START = re.compile(r"^(do|does|did|is|are|was|will|what|when|where|how|which|who|why|should|could|can|may|tell me|any)\b")
EDIT_VERB = re.compile(r"\b(make|add|include|swap|replace|change|switch|remove|drop|skip|increase|raise|reduce|lower|"
                       r"cut|move|put|set|update|upgrade|need|want|prefer|rather|instead|lighter|stay|book a|get us)\b")


class Intent(BaseModel):
    kind: Kind = "unknown"
    brief_patch: dict[str, Any] = {}
    ops: list[dict[str, Any]] = []
    topic: Topic | None = None
    topics: list[Topic] = []  # all topics of a compound question; `topic` is the first
    city: str | None = None
    day: int | None = None
    option: str | None = None
    region: str | None = None
    notes: list[str] = []  # things the traveller asked for that Surely cannot do (said honestly in the reply)
    source: Literal["rules", "llm"] = "rules"
    text: str = ""


def validate(raw: Any, text: str = "") -> Intent | None:
    """Accept an Intent from a language model only if it is well-formed; otherwise None (caller falls back to rules)."""
    if not isinstance(raw, dict):
        return None
    try:
        intent = Intent.model_validate({**raw, "source": "llm", "text": text})
    except ValidationError:
        return None
    if any(not isinstance(op, dict) or op.get("op") not in OPS for op in intent.ops):
        return None
    allowed = {"adults", "children", "child_ages", "origin", "depart", "flex_days", "nights", "cities", "budget",
               "budget_per_person", "pace", "min_stars", "interests", "food", "accessibility"}
    if any(k not in allowed for k in intent.brief_patch):
        return None
    return intent


def city_index(cat) -> dict[str, str]:
    names = {c.name.lower(): c.code for c in cat.inv.cities}
    names.update({"new delhi": "DEL", "bali": "DPS", "denpasar": "DPS", "firenze": "FLR", "roma": "ROM", "venice": "VCE"})
    names.pop("venice", None)
    return names


def _find_cities(t: str, names: dict[str, str]) -> list[str]:
    hits = []
    for name, code in names.items():
        for m in re.finditer(rf"(?<![a-z]){re.escape(name)}(?![a-z])", t):
            hits.append((m.start(), code))
    seen: list[str] = []
    for _pos, code in sorted(hits):
        if code not in seen:
            seen.append(code)
    return seen


def _num(s: str) -> int | None:
    s = s.strip().lower()
    return int(s) if s.isdigit() else NUM.get(s)


def parse_money(t: str) -> tuple[int | None, bool]:
    """(amount in INR, per_person) from phrases like '4 lakh', '₹3,50,000', 'rs 400000', 'under 5 lakh per person'."""
    per = bool(re.search(r"per\s+(person|head|adult|traveller|traveler)|each|\bpp\b|a head", t))
    best = None
    for m in re.finditer(r"(₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|k\b|thousand|rupees)?", t):
        sym, num, unit = m.group(1), m.group(2), m.group(3)
        if not (sym or unit or re.search(r"budget|under|within|upto|up to", t[max(0, m.start() - 22):m.start()])):
            continue
        v = float(num.replace(",", ""))
        if unit and unit.startswith(("lakh", "lac")):
            v *= 100_000
        elif unit and unit.startswith("crore"):
            v *= 10_000_000
        elif unit in ("k", "thousand"):
            v *= 1_000
        if v >= 10_000:
            best = int(v)
            break
    return best, per


def _travellers(t: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if m := re.search(r"(\d+|one|two|three|four|five|six)\s+(adults?|people|persons|travell?ers|pax|of us)", t):
        out["adults"] = _num(m.group(1))
    elif re.search(r"\bfor (two|2)\b|couple|honeymoon|my (wife|husband|partner)|me and my", t):
        out["adults"] = 2
    elif re.search(r"\bsolo\b|\bjust me\b|\bby myself\b", t):
        out["adults"] = 1
    if m := re.search(r"family of (\d+|two|three|four|five|six)", t):
        total = _num(m.group(1)) or 4
        out["adults"], out["children"] = 2, max(0, total - 2)
    if m := re.search(r"(\d+|one|two|three|four)\s+(kids?|child(ren)?)", t):
        out["children"] = _num(m.group(1)) or 1
    if "children" in out and (ages := re.findall(r"aged?\s+(\d{1,2})", t)):
        out["child_ages"] = [int(a) for a in ages][: out["children"]]
    return out


def _date_range(t: str) -> tuple[int, int] | None:
    """'18 to 24 June', '18-24 june', 'june 18 to 24' -> (18, 24) in June."""
    for name, num in MONTHS.items():
        if num != 6:
            continue
        m = re.search(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:-|–|to|until|till)\s*(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{name}"
                      rf"|{name}\s+(\d{{1,2}})\s*(?:-|–|to|until|till)\s*(\d{{1,2}})", t)
        if m:
            a, b = (int(m.group(1)), int(m.group(2))) if m.group(1) else (int(m.group(3)), int(m.group(4)))
            if 1 <= a < b <= 30:
                return a, b
    return None


def _depart(t: str, notes: list[str]) -> date | None:
    if rng := _date_range(t):
        return date(2027, 6, rng[0])
    for name, num in MONTHS.items():
        m = re.search(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{name}|{name}\s+(\d{{1,2}})", t)
        if m:
            day = int(m.group(1) or m.group(2))
            if num != 6:
                notes.append(f"Surely's synthetic inventory has flights and hotels from 1 to 30 June 2027 only, so I can't "
                             f"move the trip to {day} {name.title()}: pick a June date, for example \"move the trip to 15 June\".")
                return None
            return date(2027, 6, min(max(day, 1), 29))
        if re.search(rf"\b{name}\b", t):
            if num != 6:
                notes.append("Surely's synthetic inventory covers June 2027 only, so I planned in June.")
                return None
            day = 18 if re.search(r"mid|middle", t) else 5 if re.search(r"early|start|beginning|first", t) else 20 if re.search(r"late|end", t) else 10
            return date(2027, 6, day)
    return None


def _brief_fields(t: str, names: dict[str, str], notes: list[str]) -> dict[str, Any]:
    f: dict[str, Any] = _travellers(t)
    amount, per = parse_money(t)
    if amount:
        n = (f.get("adults") or 2) + (f.get("children") or 0)
        f["budget"], f["budget_per_person"] = (amount * n if per else amount), per
    if rng := _date_range(t):
        f["nights"] = rng[1] - rng[0]
    elif m := re.search(r"(\d+)\s*[- ]?\s*nights?", t):
        f["nights"] = int(m.group(1))
    elif m := re.search(r"(\d+)\s*[- ]?\s*days?\b", t):
        f["nights"] = max(1, int(m.group(1)) - 1)
    if m := re.search(r"(?:flexible|flex)\s+(?:by|for)?\s*(?:±|plus or minus)?\s*(\d)\s*days?|±\s*(\d)\s*days?", t):
        f["flex_days"] = int(m.group(1) or m.group(2))
    if d := _depart(t, notes):
        f["depart"] = d.isoformat()
    ints = sorted({tag for word, tag in INTERESTS.items() if re.search(rf"\b{word}", t)})
    if ints:
        f["interests"] = ints
    food = [v for k, v in (("vegetarian", "vegetarian"), (r"\bveg\b", "vegetarian"), ("vegan", "vegan"), ("jain", "jain"),
                           ("halal", "halal"), ("no beef", "no_beef"), ("egg-?free|no egg", "egg_free")) if re.search(k, t)]
    if food:
        f["food"] = sorted(set(food))
    if re.search(r"wheelchair|step-free|mobility|can'?t (climb|walk)|limited mobility", t):
        f["accessibility"] = ["wheelchair" if "wheelchair" in t else "limited_mobility"]
    if re.search(r"relaxed|slow|laid.?back|easy pace|not rushed|unhurried", t):
        f["pace"] = "relaxed"
    elif re.search(r"packed|busy|action|as much as possible|full days", t):
        f["pace"] = "packed"
    elif re.search(r"balanced|moderate", t):
        f["pace"] = "moderate"
    if m := re.search(r"(\d)\s*[- ]?\s*(?:star|\*|★)", t):
        f["min_stars"] = int(m.group(1))
    if m := re.search(r"(?:flying |flights? )?from\s+([a-z ]+?)(?:[,.]|\s+(?:to|for|and|we|with)\b|$)", t):
        code = names.get(m.group(1).strip())
        if code:
            f["origin"] = code
    return f


def _ask_topics(t: str) -> list[str]:
    """Every topic the message touches, in the order of TOPICS (a compound question gets every answer)."""
    found = [topic for topic, pat in TOPICS if re.search(pat, t)]
    if "weather" in found and "packing" in found:
        found.remove("weather")  # the packing list already carries the weather
    return found


GENERIC_WORDS = {"gallery", "galleria", "museum", "museums", "musée", "market", "walk", "tour", "class", "basilica", "tower",
                 "beach", "afternoon", "food", "visit", "tasting", "show", "hill", "stroll", "lunch", "pasta", "cooking",
                 "tuscan", "handmade", "central", "capitoline", "roman", "forum", "dome", "island", "centre", "center"}


def attraction_index() -> dict[str, tuple[str, str]]:
    """Distinctive lower-case words of each real attraction name ("uffizi", "eiffel", "sagrada") -> (display name, city)."""
    out: dict[str, tuple[str, str]] = {}
    for city, items in facts.attractions().items():
        for a in items:
            words = [w for w in re.findall(r"[a-zà-ÿ']+", a["name"].lower()) if len(w) >= 5 and w not in GENERIC_WORDS]
            for w in words[:2] or [a["name"].lower()]:
                out.setdefault(w.strip("'"), (a["name"], city))
    return out


def parse(text: str, cat, *, has_trip: bool = False, trip_cities: list[str] | None = None) -> Intent:
    t = " ".join(text.lower().replace("’", "'").split())
    names = city_index(cat)
    trip_cities = trip_cities or []
    notes: list[str] = []
    intent = Intent(text=text)
    if not t:
        return intent
    if re.fullmatch(r"(hi|hello|hey|namaste|help)[!. ]*", t):
        return intent.model_copy(update={"kind": "greet"})
    if re.search(r"\b(book|hold|reserve|confirm)\b.*\b(it|this|trip|everything|all)\b", t) and not re.search(r"\bbook a\b", t):
        return intent.model_copy(update={"kind": "book"})
    if m := re.search(r"(option|trip)\s*(1|2|3|one|two|three)|\b(first|second|third)\s+(option|one)", t):
        idx = _num(m.group(2)) if m.group(2) else {"first": 1, "second": 2, "third": 3}[m.group(3)]
        return intent.model_copy(update={"kind": "select", "option": ["cheapest", "best_experience", "most_flexible"][(idx or 1) - 1]})
    if re.search(r"\b(show|pick|choose|select|take|open|go (with|for))\b.*\b(cheapest|saver|best experience|most flexible)\b|^(the )?(cheapest|best experience|most flexible)( one| option)?$", t):
        label = "cheapest" if re.search(r"cheapest|saver", t) else "most_flexible" if "flexible" in t else "best_experience"
        return intent.model_copy(update={"kind": "select", "option": label})

    if has_trip and re.search(r"\b(cheaper|less expensive|save (some )?money|lower (the )?(price|cost)|too expensive)\b", t):
        return intent.model_copy(update={"kind": "select", "option": "cheapest"})

    cities_here = _find_cities(t, names)
    dest = [c for c in cities_here if c != "DEL"]
    attractions = attraction_index()
    named = next(((disp, city) for key, (disp, city) in attractions.items() if re.search(rf"(?<![a-zà-ÿ]){re.escape(key)}", t)), None)
    is_question = bool(QUESTION_START.match(t)) or t.endswith("?")
    # ---- edits (need a trip) ------------------------------------------------------------------------------
    if has_trip:
        ops: list[dict[str, Any]] = []
        patch = _brief_fields(t, names, notes)
        if m := re.search(r"\bday\s*(\d+)\b", t):
            day = int(m.group(1))
        else:
            day = None
        if re.search(r"(lighter|easier|less busy|too busy|too much|slow(er)?|fewer|relax(ed)?\b|free up|take it easy)", t) and (day or "day" in t):
            ops.append({"op": "light_day", "n": day})
        more = re.search(r"\b(?:add|extend(?:\s+(?:it|the trip))?\s+by|another|(a|one|two|three|\d+)\s+more)\s*(a|an|one|two|three|\d+)?\s*(?:more|extra)?\s*(nights?|days?)\b", t)
        less = re.search(r"\b(?:remove|cut|shorten(?:\s+(?:it|the trip))?\s+by|drop)\s+(a|one|two|three|\d+)?\s*(nights?|days?)\b"
                         r"|\b(a|one|two|three|\d+)\s+(nights?|days?)\s+(?:less|fewer|shorter)\b", t)
        if more and not re.search(r"\bday\s*\d", t):
            patch.pop("nights", None)  # "add 2 nights" is two more, not a 2-night trip
            k = _num(more.group(2) or more.group(1) or "1") or 1
            ops.append({"op": "nights_delta", "delta": k})
        elif less:
            patch.pop("nights", None)
            k = _num(less.group(1) or less.group(3) or "1") or 1
            ops.append({"op": "nights_delta", "delta": -k})
        if re.search(r"rest day|day off|do nothing|day to rest", t):
            ops.append({"op": "rest_day", "n": day})
        swap = re.search(r"(?:swap|replace|switch|change)\s+([a-z ]+?)\s+(?:for|with|to|by)\s+([a-z ]+?)(?:\s+and\b|,|\.|$)", t)
        if swap and (a := names.get(swap.group(1).strip())) and (b := names.get(swap.group(2).strip())):
            ops.append({"op": "swap_city", "from": a, "to": b})
        elif m := re.search(r"(?:drop|remove|skip|cut|leave out)\s+([a-z ]+?)(?:\s+and\b|,|\.|$)", t):
            if c := names.get(m.group(1).strip()):
                ops.append({"op": "remove_city", "city": c})
        elif m := re.search(r"\badd\s+(?:a\s+|an\s+)?([a-z ]+?)(?:\s+(?:to|as)\b|\s+and\b|,|\.|$)", t):
            if (c := names.get(m.group(1).strip())) and c not in trip_cities:
                ops.append({"op": "add_city", "city": c})
        tag = next((v for k, v in TAGS.items() if re.search(rf"\b{k}", t)), None)
        wants = re.search(r"\b(add|include|put in|want|like|do|have|join|try|see|visit|go to|book)\b", t)
        if wants and (tag or named) and not any(o["op"] in ("add_city", "swap_city", "remove_city") for o in ops) and \
                (not is_question or re.match(r"(can|could) (we|i)\b", t)):
            city = (named[1] if named else (dest[-1] if dest else None))
            ops.append({"op": "add_must_do", "tag": None if named else tag, "city": city,
                        "name": named[0] if named else None})
            if re.search(r"\b(at night|in the evening|evening|after dark|sunset)\b", t):
                notes.append("Surely schedules activities in morning and afternoon slots (before 7 pm), so I can add it "
                             "in the afternoon; its night-time hours are not in the facts store.")
        for area, pat in AREAS:
            if re.search(pat, t) and re.search(r"hotel|stay|accommodation|room|place|sleep", t):
                ops.append({"op": "hotel_area", "city": dest[0] if dest else None, "area": area})
                break
        if "food" in patch:
            ops.append({"op": "food_add", "value": patch.pop("food")})
        if "accessibility" in patch:
            ops.append({"op": "accessibility_add", "value": patch.pop("accessibility")})
        if "interests" in patch and not (wants and tag) and not re.search(r"interest|into|love|enjoy|like", t):
            patch.pop("interests")
        keys = set(patch) - {"adults", "children"} if not re.search(r"adult|people|kids?|child|family|travell?ers?|persons|pax|of us", t) else set(patch)
        patch = {k: v for k, v in patch.items() if k in keys}
        topics_here = _ask_topics(t)
        only_incidental = bool(topics_here) and not ops and not EDIT_VERB.search(t)  # "weather in Rome on 14 June"
        if (ops or patch) and not only_incidental:
            return intent.model_copy(update={"kind": "edit", "ops": ops, "brief_patch": patch, "notes": notes, "day": day})
    # ---- questions ----------------------------------------------------------------------------------------
    topics = _ask_topics(t)
    if topics and (is_question or not _brief_fields(t, names, [])) and not (has_trip is False and re.search(r"\d+\s*(nights?|days?)", t)):
        city = next((c for c in dest if c in trip_cities), dest[0] if dest else None)
        day = int(m.group(1)) if (m := re.search(r"\bday\s*(\d+)\b", t)) else None
        return intent.model_copy(update={"kind": "ask", "topic": topics[0], "topics": topics, "city": city, "day": day, "notes": notes})
    if has_trip and is_question and (m := re.search(r"\bday\s*(\d+)\b", t)):
        return intent.model_copy(update={"kind": "ask", "topic": "day", "day": int(m.group(1))})
    # ---- plan / discover ----------------------------------------------------------------------------------
    fields = _brief_fields(t, names, notes)
    region = "europe" if "europe" in t else "asia" if "asia" in t else None
    if dest or fields.get("nights") or fields.get("budget"):
        if dest:
            fields["cities"] = [{"code": c, "must": True} for c in dest]
        kind = "plan" if dest else "discover"
        return intent.model_copy(update={"kind": kind, "brief_patch": fields, "region": region, "notes": notes})
    if region:
        return intent.model_copy(update={"kind": "discover", "brief_patch": fields, "region": region, "notes": notes})
    return intent.model_copy(update={"notes": notes})
