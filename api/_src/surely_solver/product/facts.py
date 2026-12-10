"""Read-only access to the curated facts store (`facts/*.json`, built by `scripts\\build-facts.ps1`).

Every fact returned carries its source name, URL, licence and last-checked date, so the UI can show a source chip and
the assistant can only repeat what is stored here. If a fact is not in the store, callers must say so (never invent).
"""

from __future__ import annotations

import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

SECTIONS = ("entry_visa", "insurance", "weather", "money", "connectivity", "transport", "food", "safety", "packing",
            "closures", "phrases")


def facts_dir() -> Path:
    env = os.environ.get("SURELY_FACTS")
    return Path(env) if env else Path(__file__).resolve().parents[3] / "facts"


@lru_cache(maxsize=None)
def _load(name: str) -> dict[str, Any]:
    path = facts_dir() / name
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def source_of(fact: dict[str, Any]) -> dict[str, str]:
    return {"name": fact.get("source_name", ""), "url": fact.get("source_url", ""),
            "licence": fact.get("licence", ""), "checked": fact.get("last_checked", "")}


def guide_facts(scopes: list[str], section: str | None = None) -> list[dict[str, Any]]:
    """Facts for the given scopes (city codes, country codes, 'SCHENGEN'), in scope order, optionally one section."""
    out: list[dict[str, Any]] = []
    for scope in scopes:
        for f in _load("guides.json").get("facts", []):
            if f["scope"] == scope and (section is None or f["section"] == section):
                out.append(f)
    return out


def countries_covered() -> set[str]:
    return {f["scope"] for f in _load("guides.json").get("facts", []) if len(f["scope"]) == 2}


def has_guide(country: str) -> bool:
    return country in countries_covered()


def climate(city: str, day: date) -> dict[str, Any] | None:
    """What is usual on that day (mean of 2015 to 2024, +/-3 days). June only: the inventory covers June 2027."""
    data = _load("climate.json")
    if day.month != 6 or city not in data.get("cities", {}):
        return None
    high, low, rain_mm, rainy = data["cities"][city]["days"][str(day.day)]
    return {"high_c": high, "low_c": low, "rain_mm_per_day": rain_mm, "rainy_days_pct": rainy,
            "source": {"name": data["source_name"], "url": data["source_url"], "licence": data["licence"],
                       "checked": data["last_checked"]}, "kind": "usual conditions, not a forecast"}


def climate_source() -> dict[str, str]:
    d = _load("climate.json")
    return {"name": d.get("source_name", ""), "url": d.get("source_url", ""), "licence": d.get("licence", ""),
            "checked": d.get("last_checked", "")}


def holidays(country: str, start: date, end: date) -> list[dict[str, Any]]:
    data = _load("holidays.json")
    out = []
    for h in data.get("countries", {}).get(country, []):
        if start.isoformat() <= h["date"] <= end.isoformat():
            out.append({**h, "source": {"name": data["source_name"], "url": data["source_url"],
                                        "licence": data["licence"], "checked": data["last_checked"]}})
    return out


def dishes(city: str, vegetarian: bool = False) -> list[dict[str, Any]]:
    items = _load("dishes.json").get("cities", {}).get(city, [])
    return [d for d in items if d["vegetarian_as_usually_made"]] if vegetarian else list(items)


def phrases(country: str) -> dict[str, Any] | None:
    return _load("phrases.json").get(country)


def attractions(city: str | None = None) -> Any:
    data = _load("attractions.json")
    return data.get("cities", {}) if city is None else data.get("cities", {}).get(city, [])


def fx() -> dict[str, Any]:
    return _load("fx.json")


def covered_note(country: str) -> str:
    return "" if has_guide(country) else (
        "Surely's facts store does not cover this country yet, so no visa, money or safety guidance is shown for it. "
        "Check the official government pages.")
