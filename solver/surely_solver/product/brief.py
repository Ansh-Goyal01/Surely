"""The Trip Brief: everything the traveller told us, as editable fields, and its translation into a TripSpec.

The frozen TripSpec only holds what the solver constrains. The Brief adds the rest (food needs, hotel area, light and
rest days, per-person budget display, assumed fields) without touching the frozen schema. Editing a field here and
re-solving is how both the chip editor and chat edits work.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from surely_models import CityRule, TripSpec

from surely_solver.catalog import Catalog

Pace = Literal["relaxed", "moderate", "packed"]
Area = Literal["any", "central", "quiet", "near_transport"]
PACE_TEXT = {"relaxed": "Relaxed", "moderate": "Balanced", "packed": "Packed"}
TAG_WORDS = {"cooking": "cooking class", "museums": "museums", "food": "food experiences", "history": "history",
             "architecture": "architecture", "nightlife": "nightlife", "beaches": "beaches", "temples": "temples",
             "nature": "nature", "shopping": "shopping"}
DEFAULT_DEPART = date(2027, 6, 10)


class BriefCity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    must: bool = True


class MustDo(BaseModel):
    """A wanted experience: a tag (any city, or one city) and/or one specific activity."""
    model_config = ConfigDict(extra="forbid")
    tag: str | None = None
    city: str | None = None
    activity_id: str | None = None
    label: str = ""


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adults: int = Field(2, ge=1)
    children: int = Field(0, ge=0)
    child_ages: list[int] = []
    origin: str = "DEL"
    depart: date = DEFAULT_DEPART
    flex_days: int = Field(0, ge=0, le=5)
    nights: int = Field(10, ge=1)
    cities: list[BriefCity] = []
    budget: int = Field(400_000, gt=0)  # always the TOTAL in INR; `budget_per_person` only changes how it is shown
    budget_per_person: bool = False
    pace: Pace = "moderate"
    min_stars: int = Field(3, ge=0, le=5)
    hotel_areas: dict[str, Area] = {}  # city code -> wanted area
    interests: list[str] = []
    food: list[str] = []  # vegetarian | jain | halal | no_beef | egg_free | allergy:<x>
    accessibility: list[str] = []
    must_do: list[MustDo] = []
    light_days: list[date] = []  # calendar dates with at most one activity ("make day 4 lighter" is resolved to a date)
    rest_days: list[date] = []  # calendar dates with no activities
    avoid_activities: list[str] = []  # activities the traveller swapped out: never offered again
    pin_days: dict[str, date] = {}  # activity id -> the day the traveller moved it to (kept only if the activity is in the trip)
    assumed: list[str] = []  # brief fields the system filled in (shown as editable "I assumed" chips)

    @property
    def travellers(self) -> int:
        return self.adults + self.children

    def city_codes(self) -> list[str]:
        return [c.code for c in self.cities]


def cheapest_activity(cat: Catalog, city: str, tag: str) -> str | None:
    acts = [a for a in cat.activities_by_city.get(city, []) if a.tag == tag]
    return min(acts, key=lambda a: (a.price, a.id)).id if acts else None


def to_spec(brief: Brief, cat: Catalog | None = None) -> TripSpec:
    """Brief -> TripSpec (the same per-city night rules the Go intake uses)."""
    n = len(brief.cities)
    per = brief.nights // n if n else brief.nights
    min_n = 2 if per >= 3 else 1
    max_n = min(5, brief.nights)
    if n:  # a city may hold more than five nights when the trip needs it (Paris alone for 7 nights)
        max_n = max(max_n, -(-brief.nights // n))
    rules = [CityRule(code=c.code, must=c.must, min_nights=min_n, max_nights=max(max_n, min_n)) for c in brief.cities]
    ids: list[str] = []
    tags: list[str] = []
    for m in brief.must_do:
        if m.activity_id:
            ids.append(m.activity_id)
        elif m.tag and m.city and cat is not None:
            pick = cheapest_activity(cat, m.city, m.tag)
            if pick and m.city in brief.city_codes():
                ids.append(pick)
        elif m.tag and not m.city:
            tags.append(m.tag)
    return TripSpec(
        adults=brief.adults, children=brief.children, origin=brief.origin,
        depart_earliest=brief.depart - timedelta(days=brief.flex_days),
        return_latest=brief.depart + timedelta(days=brief.nights + brief.flex_days),
        total_nights_min=brief.nights, total_nights_max=brief.nights, cities=rules, budget=brief.budget,
        min_stars=brief.min_stars, pace=brief.pace, interests=list(brief.interests),
        accessibility=list(brief.accessibility), required_activity_ids=sorted(set(ids)),
        required_activity_tags=sorted(set(tags)))


def brief_from_spec(spec: TripSpec, *, assumed: list[str] | None = None) -> Brief:
    nights = spec.total_nights_max or (spec.return_latest - spec.depart_earliest).days
    flex = 0
    return Brief(adults=spec.adults, children=spec.children, origin=spec.origin,
                 depart=spec.depart_earliest + timedelta(days=flex), flex_days=flex, nights=nights,
                 cities=[BriefCity(code=c.code, must=c.must) for c in spec.cities], budget=spec.budget,
                 pace=spec.pace, min_stars=spec.min_stars, interests=list(spec.interests),
                 accessibility=list(spec.accessibility),
                 must_do=[MustDo(tag=t, label=TAG_WORDS.get(t, t)) for t in spec.required_activity_tags]
                 + [MustDo(activity_id=a, label=a) for a in spec.required_activity_ids],
                 assumed=assumed or [])


def money(n: int) -> str:
    """Indian digit grouping: 4,00,000."""
    s = str(abs(int(n)))
    head, tail = s[:-3], s[-3:]
    if head:
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        tail = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + "₹" + tail


def chips(brief: Brief, names: dict[str, str]) -> list[dict[str, object]]:
    """The brief as plain-language chips, in display order. `assumed` marks chips Surely filled in."""
    def chip(key: str, label: str, value: str) -> dict[str, object]:
        return {"key": key, "label": label, "value": value, "assumed": key in brief.assumed}

    who = f"{brief.adults} adult{'s' if brief.adults != 1 else ''}"
    if brief.children:
        ages = f" (ages {', '.join(map(str, brief.child_ages))})" if brief.child_ages else ""
        who += f", {brief.children} child{'ren' if brief.children != 1 else ''}{ages}"
    when = f"{brief.depart.day} {brief.depart:%b %Y} · {brief.nights} nights"
    when += f" · flexible by {brief.flex_days} days" if brief.flex_days else " · fixed dates"
    cities = " · ".join(names.get(c.code, c.code) + ("" if c.must else " (optional)") for c in brief.cities) or "Not chosen yet"
    total = money(brief.budget)
    per = money(brief.budget // brief.travellers)
    budget = f"{per} per person ({total} total)" if brief.budget_per_person else f"{total} total ({per} per person)"
    stay = f"{brief.min_stars}★ or better" if brief.min_stars else "Any star rating"
    areas = [f"{AREA_LABEL[a]} in {names.get(c, c)}" for c, a in brief.hotel_areas.items() if a != "any"]
    if areas:
        stay += " · " + ", ".join(areas)
    out = [chip("travellers", "Travellers", who), chip("origin", "Flying from", names.get(brief.origin, brief.origin)),
           chip("dates", "Dates", when), chip("cities", "Cities", cities), chip("budget", "Budget", budget),
           chip("pace", "Pace", PACE_TEXT[brief.pace]), chip("hotels", "Hotels", stay),
           chip("interests", "Interests", ", ".join(brief.interests) or "Not stated")]
    if brief.food:
        out.append(chip("food", "Food needs", ", ".join(f.replace("_", " ") for f in brief.food)))
    if brief.accessibility:
        out.append(chip("accessibility", "Accessibility", ", ".join(a.replace("_", " ") for a in brief.accessibility)))
    if brief.must_do:
        out.append(chip("must_do", "Must-do", ", ".join(m.label or m.tag or "" for m in brief.must_do)))
    if brief.light_days or brief.rest_days:
        bits = [f"{d:%a} {d.day} {d:%b} lighter" for d in brief.light_days] \
            + [f"{d:%a} {d.day} {d:%b} rest day" for d in brief.rest_days]
        out.append(chip("days", "Day changes", ", ".join(bits)))
    if brief.avoid_activities or brief.pin_days:
        bits = ([f"{len(brief.avoid_activities)} swapped out"] if brief.avoid_activities else []) \
            + ([f"{len(brief.pin_days)} moved to another day"] if brief.pin_days else [])
        out.append(chip("swaps", "Activity changes", ", ".join(bits)))
    return out


AREA_LABEL = {"any": "any area", "central": "central", "quiet": "a quiet area", "near_transport": "near the station"}


def apply_patch(brief: Brief, patch: dict[str, object]) -> Brief:
    """Return a new Brief with `patch` applied. Unknown keys raise: the UI and the assistant only send known ones."""
    data = brief.model_dump(mode="json")
    for key, value in patch.items():
        if key not in data:
            raise KeyError(f"unknown brief field {key!r}")
        data[key] = value
    # a field the traveller sets is no longer an assumption
    touched = {"adults": "travellers", "children": "travellers", "origin": "origin", "depart": "dates", "nights": "dates",
               "flex_days": "dates", "budget": "budget", "pace": "pace", "min_stars": "hotels", "cities": "cities",
               "interests": "interests"}
    done = {touched[k] for k in patch if k in touched}
    data["assumed"] = [a for a in data["assumed"] if a not in done]
    return Brief.model_validate(data)
