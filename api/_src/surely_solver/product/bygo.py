"""Before you go (spec 3.8): the "no Googling" pack, assembled ONLY from the sourced facts store.

Each country section is shown when the store covers that country (France, Italy and Spain for Indian passport holders);
otherwise the pack says so and points to official pages, rather than guessing. Weather is the usual conditions for the
trip dates, packing is derived from that weather and the activities, and every item carries its source.
"""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.product import facts
from surely_solver.product.brief import Brief
from surely_solver.product.labels import Labeler

COUNTRY_NAMES = {"FR": "France", "IT": "Italy", "ES": "Spain", "NL": "Netherlands", "CZ": "Czechia", "AT": "Austria",
                 "TR": "Türkiye", "AE": "United Arab Emirates", "ID": "Indonesia", "JP": "Japan", "SG": "Singapore",
                 "TH": "Thailand", "HK": "Hong Kong", "GB": "United Kingdom", "MO": "Macau", "MY": "Malaysia",
                 "KR": "South Korea", "MV": "Maldives", "US": "United States", "AU": "Australia", "ZA": "South Africa",
                 "CH": "Switzerland", "GR": "Greece"}
SECTION_TITLES = {"entry_visa": "Entry and visa", "insurance": "Insurance", "money": "Money", "connectivity": "Connectivity and power",
                  "transport": "Getting around", "food": "Food", "safety": "Safety", "packing": "Dress and culture"}
SCHENGEN = {"FR", "IT", "ES", "NL", "CZ", "AT", "CH", "GR"}  # Switzerland and Greece are Schengen members too
PASSPORT_NOTE = ("This pack assumes an Indian passport. Rules change: confirm on the official site before you apply or travel.")


class FactItem(BaseModel):
    title: str
    text: str
    source: dict[str, str]
    scope: str = ""


class Section(BaseModel):
    key: str
    title: str
    items: list[FactItem]


class CountryPack(BaseModel):
    code: str
    name: str
    covered: bool
    note: str
    cities: list[str]
    sections: list[Section]


class PackItem(BaseModel):
    item: str
    reason: str
    source: dict[str, str] | None = None


class WeatherRow(BaseModel):
    city: str
    name: str
    nights: str
    high_c: float
    low_c: float
    rainy_days_pct: int
    rain_mm_per_day: float


class Closure(BaseModel):
    date: date
    country: str
    name: str
    note: str
    regional: bool
    source: dict[str, str]


class BeforeYouGo(BaseModel):
    passport_note: str
    countries: list[CountryPack]
    weather: list[WeatherRow]
    weather_source: dict[str, str]
    packing: list[PackItem]
    closures: list[Closure]
    phrases: list[dict]
    sources: list[dict[str, str]]


def _item(f: dict) -> FactItem:
    return FactItem(title=f["title"], text=f["text"], source=facts.source_of(f), scope=f["scope"])


def before_you_go(itn: Itinerary, brief: Brief, cat: Catalog, lab: Labeler) -> BeforeYouGo:
    stays = sorted(itn.stays, key=lambda s: s.check_in)
    countries: dict[str, list[str]] = {}
    for s in stays:
        countries.setdefault(cat.city[s.city].country, []).append(s.city)
    packs: list[CountryPack] = []
    for cc, cities in countries.items():
        covered = facts.has_guide(cc)
        schengen_only = cc in SCHENGEN and not covered  # Schengen-wide rules still apply to every member country
        scopes = [cc, *dict.fromkeys(cities)] + (["SCHENGEN"] if cc in SCHENGEN else [])
        sections: list[Section] = []
        if covered or schengen_only:
            for key, title in SECTION_TITLES.items():
                if schengen_only and key not in ("entry_visa", "insurance"):
                    continue
                items = [_item(f) for f in facts.guide_facts(scopes, key)]
                if key == "food":
                    for c in dict.fromkeys(cities):
                        for d in facts.dishes(c, vegetarian="vegetarian" in brief.food):
                            items.append(FactItem(title=f"{lab.city_name(c)}: {d['name']}", scope=c,
                                                  text=("Usually vegetarian: confirm the ingredients." if d["vegetarian_as_usually_made"]
                                                        else "Not vegetarian."), source=facts.source_of(d)))
                if items:
                    sections.append(Section(key=key, title=title, items=items))
        packs.append(CountryPack(
            code=cc, name=COUNTRY_NAMES.get(cc, cc), covered=covered, cities=[lab.city_name(c) for c in dict.fromkeys(cities)],
            note=PASSPORT_NOTE if covered else (
                "Only the Schengen-wide visa and insurance rules are in Surely's facts store for this country; "
                "its money, safety and transport notes are not covered yet. Check the official government pages."
                if schengen_only else facts.covered_note(cc)), sections=sections))

    weather: list[WeatherRow] = []
    for s in stays:
        mid = s.check_in + timedelta(days=max(0, (s.check_out - s.check_in).days // 2))
        wx = facts.climate(s.city, mid)
        if wx:
            weather.append(WeatherRow(city=s.city, name=lab.city_name(s.city),
                                      nights=f"{s.check_in.day} {s.check_in:%b} to {s.check_out.day} {s.check_out:%b}",
                                      high_c=wx["high_c"], low_c=wx["low_c"], rainy_days_pct=wx["rainy_days_pct"],
                                      rain_mm_per_day=wx["rain_mm_per_day"]))
    packing = _packing(itn, brief, cat, weather, countries)
    first, last = min(g.dep_local.date() for g in itn.flights), max(g.arr_local.date() for g in itn.flights)
    closures: list[Closure] = []
    for cc in countries:
        for h in facts.holidays(cc, first, last):
            closures.append(Closure(date=date.fromisoformat(h["date"]), country=COUNTRY_NAMES.get(cc, cc), name=h["name"],
                                    regional=h["regional"], source=h["source"],
                                    note="Public holiday: some museums and shops close or change hours."
                                    + (" Regional holiday." if h["regional"] else "")))
    closures.sort(key=lambda c: c.date)
    phrase_sets = [{"country": COUNTRY_NAMES.get(cc, cc), **p} for cc in countries if (p := facts.phrases(cc))]
    seen: dict[str, dict[str, str]] = {}
    for pack in packs:
        for sec in pack.sections:
            for it in sec.items:
                seen.setdefault(it.source["url"], it.source)
    for w in weather[:1]:
        seen.setdefault(facts.climate_source()["url"], facts.climate_source())
    return BeforeYouGo(passport_note=PASSPORT_NOTE, countries=packs, weather=weather, weather_source=facts.climate_source(),
                       packing=packing, closures=closures, phrases=phrase_sets, sources=list(seen.values()))


def _packing(itn: Itinerary, brief: Brief, cat: Catalog, weather: list[WeatherRow],
             countries: dict[str, list[str]]) -> list[PackItem]:
    src = facts.climate_source()
    items: list[PackItem] = [
        PackItem(item="Passport, visa and printed bookings", reason="Needed at the border and at check-in"),
    ]
    if set(countries) & SCHENGEN:  # only a Schengen visa requires the insurance certificate
        items.append(PackItem(item="Travel medical insurance certificate", reason="Required for a Schengen visa application"))
    if weather:
        hi, lo = max(w.high_c for w in weather), min(w.low_c for w in weather)
        wet = max(w.rainy_days_pct for w in weather)
        if hi >= 27:
            items.append(PackItem(item="Light, breathable clothes, sunscreen and a hat",
                                  reason=f"Usual daytime highs reach {round(hi)}°C on this trip", source=src))
        if lo <= 15:
            items.append(PackItem(item="A light jacket or sweater for evenings",
                                  reason=f"Usual nights fall to {round(lo)}°C", source=src))
        if wet >= 30:
            items.append(PackItem(item="Compact umbrella or light rain jacket",
                                  reason=f"Rain falls on about {wet}% of days in the wettest stop", source=src))
    items.append(PackItem(item="Comfortable walking shoes", reason="City trips involve a lot of walking"))
    sight_tags = {"museums", "history", "architecture"}
    if any(cat.activity[a.activity_id].tag in sight_tags for a in itn.activities):
        for f in facts.guide_facts([c for cs in countries.values() for c in cs], "packing"):
            items.append(PackItem(item="A scarf or light cover for shoulders and knees", reason=f["text"], source=facts.source_of(f)))
            break
    for cc in countries:
        plug = [f for f in facts.guide_facts([cc], "connectivity") if "plug" in f["title"].lower()]
        if plug:
            items.append(PackItem(item="A travel plug adapter", reason=plug[0]["text"], source=facts.source_of(plug[0])))
            break
    if "vegetarian" in brief.food:
        items.append(PackItem(item="Snacks and the 'I am vegetarian' phrase card", reason="Vegetarian options can be limited in traditional restaurants"))
    if brief.children:
        items.append(PackItem(item="Children's medicines and a copy of their passports", reason="Travelling with children"))
    return items
