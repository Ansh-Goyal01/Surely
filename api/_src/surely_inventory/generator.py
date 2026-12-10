"""Seeded SYNTHETIC inventory: plausible structure, not real TBO data (honesty rule 2).

The original 13 cities (origin DEL + 12 destinations) and, added after them, 15 world cities: a hub-and-spoke
flight network with real time zones and per-airport MCTs, hotels with last-cancellation-date (LCD) policies,
transfers and activities with closed days. Every flight departs and arrives on the same local calendar day.

The world cities are generated from their own seeded stream after the original 13, so the original inventory, and
every figure computed from it, is unchanged. None of them is a hub, so a trip among the original cities never routes
through one.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from surely_models import Activity, City, Flight, Hotel, Inventory, Transfer

DEFAULT_SEED = 20261107
DEFAULT_START = date(2027, 6, 1)
DEFAULT_END = date(2027, 6, 30)

# code, name, country, tz, lat, lon, mct, hub, base hotel rate (INR), peak month, tags
_CITIES = [
    ("DEL", "Delhi", "IN", "Asia/Kolkata", 28.56, 77.10, 90, False, 7000, 11, ["food", "history"]),
    ("PAR", "Paris", "FR", "Europe/Paris", 48.86, 2.35, 60, False, 11000, 6, ["museums", "food", "architecture", "shopping"]),
    ("ROM", "Rome", "IT", "Europe/Rome", 41.90, 12.50, 60, False, 9500, 5, ["history", "museums", "food", "architecture"]),
    ("FLR", "Florence", "IT", "Europe/Rome", 43.77, 11.26, 45, False, 8500, 5, ["museums", "food", "architecture", "cooking"]),
    ("BCN", "Barcelona", "ES", "Europe/Madrid", 41.39, 2.17, 60, False, 8500, 6, ["architecture", "food", "beaches", "nightlife", "cooking"]),
    ("AMS", "Amsterdam", "NL", "Europe/Amsterdam", 52.37, 4.90, 60, True, 11500, 6, ["museums", "nightlife", "architecture"]),
    ("PRG", "Prague", "CZ", "Europe/Prague", 50.08, 14.43, 45, False, 6000, 6, ["history", "architecture", "nightlife"]),
    ("VIE", "Vienna", "AT", "Europe/Vienna", 48.21, 16.37, 45, False, 9000, 6, ["museums", "history", "food", "architecture"]),
    ("IST", "Istanbul", "TR", "Europe/Istanbul", 41.01, 28.98, 75, True, 6500, 5, ["history", "food", "shopping", "architecture"]),
    ("DXB", "Dubai", "AE", "Asia/Dubai", 25.20, 55.27, 90, True, 12000, 2, ["shopping", "nightlife", "architecture"]),
    ("DPS", "Bali", "ID", "Asia/Makassar", -8.65, 115.22, 60, False, 5500, 7, ["beaches", "nature", "temples", "cooking"]),
    ("KYO", "Kyoto", "JP", "Asia/Tokyo", 35.01, 135.77, 60, False, 10000, 4, ["temples", "history", "food", "nature", "cooking"]),
    ("SIN", "Singapore", "SG", "Asia/Singapore", 1.35, 103.82, 75, True, 13000, 7, ["food", "nature", "shopping", "nightlife"]),
]

# World cities, added 2026-12-10: the most-visited cities of 2025 by international arrivals (Euromonitor Top 100 City
# Destinations 2025: Bangkok, Hong Kong, London, Macau, Antalya, Kuala Lumpur; Istanbul, Dubai and Paris were already
# here) and other cities travellers from India book most. Same columns as _CITIES; none is a hub.
_WORLD_CITIES = [
    ("BKK", "Bangkok", "TH", "Asia/Bangkok", 13.75, 100.50, 60, False, 6000, 12, ["food", "temples", "nightlife", "shopping"]),
    ("HKG", "Hong Kong", "HK", "Asia/Hong_Kong", 22.32, 114.17, 60, False, 13000, 11, ["food", "shopping", "nightlife", "nature"]),
    ("LON", "London", "GB", "Europe/London", 51.51, -0.13, 75, False, 15000, 7, ["museums", "history", "shopping", "food"]),
    ("MFM", "Macau", "MO", "Asia/Macau", 22.20, 113.54, 45, False, 11000, 11, ["history", "food", "nightlife"]),
    ("AYT", "Antalya", "TR", "Europe/Istanbul", 36.90, 30.70, 45, False, 7000, 7, ["beaches", "history", "nature"]),
    ("KUL", "Kuala Lumpur", "MY", "Asia/Kuala_Lumpur", 3.14, 101.69, 60, False, 6000, 7, ["food", "shopping", "architecture", "nature"]),
    ("TYO", "Tokyo", "JP", "Asia/Tokyo", 35.68, 139.69, 60, False, 13000, 4, ["food", "museums", "shopping", "temples", "nightlife"]),
    ("SEL", "Seoul", "KR", "Asia/Seoul", 37.57, 126.98, 60, False, 10000, 10, ["food", "shopping", "history", "nightlife"]),
    ("HKT", "Phuket", "TH", "Asia/Bangkok", 7.88, 98.39, 45, False, 7000, 1, ["beaches", "nature", "nightlife"]),
    ("MLE", "Maldives", "MV", "Indian/Maldives", 4.18, 73.51, 60, False, 22000, 2, ["beaches", "nature"]),
    ("NYC", "New York", "US", "America/New_York", 40.71, -74.01, 90, False, 18000, 6, ["museums", "food", "shopping", "architecture", "nightlife"]),
    ("SYD", "Sydney", "AU", "Australia/Sydney", -33.87, 151.21, 75, False, 14000, 12, ["beaches", "nature", "food", "architecture"]),
    ("CPT", "Cape Town", "ZA", "Africa/Johannesburg", -33.92, 18.42, 60, False, 8000, 1, ["nature", "beaches", "food"]),
    ("ZRH", "Zurich", "CH", "Europe/Zurich", 47.38, 8.54, 45, False, 16000, 7, ["nature", "architecture", "food"]),
    ("JTR", "Santorini", "GR", "Europe/Athens", 36.39, 25.46, 45, False, 14000, 7, ["beaches", "nature", "food"]),
]
_WORLD_LINKS = [
    # from Delhi (a flight that cannot land the same local day is dropped, as for every route)
    *[("DEL", x) for x in ["BKK", "HKG", "LON", "KUL", "TYO", "SEL", "HKT", "MLE", "NYC", "SYD", "ZRH"]],
    # through the existing hubs (Amsterdam, Istanbul, Dubai, Singapore)
    *[("DXB", x) for x in ["BKK", "LON", "MLE", "CPT", "ZRH", "JTR", "NYC"]],
    *[("IST", x) for x in ["AYT", "JTR", "LON", "ZRH"]],
    *[("SIN", x) for x in ["BKK", "HKG", "MFM", "KUL", "HKT", "SYD", "TYO", "SEL", "MLE"]],
    *[("AMS", x) for x in ["LON", "NYC", "ZRH"]],
    # within a region, for the classic combinations
    ("BKK", "HKT"), ("BKK", "HKG"), ("BKK", "KUL"), ("BKK", "MFM"), ("HKT", "KUL"), ("HKG", "MFM"), ("HKG", "TYO"),
    ("HKG", "SEL"), ("TYO", "SEL"), ("TYO", "KYO"), ("TYO", "SYD"), ("LON", "PAR"), ("LON", "ROM"), ("LON", "NYC"),
    ("LON", "ZRH"), ("ZRH", "PAR"), ("ZRH", "ROM"), ("ZRH", "VIE"), ("ZRH", "FLR"), ("JTR", "ROM"), ("JTR", "AYT"),
    ("NYC", "PAR"), ("MLE", "KUL"),
]

_EU = ["PAR", "ROM", "FLR", "BCN", "AMS", "PRG", "VIE"]
_LINKS = (
    [(a, b) for i, a in enumerate(_EU) for b in _EU[i + 1:]]
    + [("IST", x) for x in _EU + ["DEL", "DXB", "SIN"]]
    + [("DXB", x) for x in _EU + ["DEL", "SIN", "DPS", "KYO"]]
    + [("SIN", x) for x in ["DEL", "DPS", "KYO", "PAR", "AMS"]]
    + [("DEL", x) for x in ["PAR", "ROM", "AMS", "VIE"]]
)

_DEP_WINDOWS = [(6, 9), (11, 14), (16, 20)]
_STAR_FACTOR = {3: 0.75, 4: 1.0, 5: 1.9}
_HOTEL_ADJ = ["Aurora", "Meridian", "Grand", "Regent"]
_HOTEL_OCC = [2, 2, 4, 4]
_CHECKIN_H = [14, 12, 15, 14]
_POLICIES = [(True, 0, "full"), (False, 3, "first_night"), (False, 7, "first_night"), (False, 14, "full")]
_ACT_DURATIONS = [90, 120, 150, 180, 240]


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dphi, dlmb = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _season(peak: int) -> dict[int, int]:
    out = {}
    for m in range(1, 13):
        dist = min(abs(m - peak), 12 - abs(m - peak))
        out[m] = max(2, 10 - round(dist * 1.4))
    return out


def _make_cities(rows: list = _CITIES) -> list[City]:
    return [
        City(code=c, name=n, country=cc, tz=tz, lat=la, lon=lo, mct_minutes=mct, hub=hub,
             season=_season(peak), tags=tags)
        for c, n, cc, tz, la, lo, mct, hub, _base, peak, tags in rows
    ]


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(i) for i in range((end - start).days + 1)]


def _make_flights(rng: random.Random, cities: dict[str, City], days: list[date], links: list = _LINKS) -> list[Flight]:
    flights: list[Flight] = []
    for a, b in links:
        km = _haversine_km((cities[a].lat, cities[a].lon), (cities[b].lat, cities[b].lon))
        for origin, dest in ((a, b), (b, a)):
            o_tz, d_tz = ZoneInfo(cities[origin].tz), ZoneInfo(cities[dest].tz)
            for day in days:
                weekend = 1.15 if day.weekday() >= 4 else 1.0
                for slot, (h0, h1) in enumerate(_DEP_WINDOWS):
                    dep = datetime.combine(day, time(rng.randint(h0, h1 - 1), rng.randrange(0, 60, 5)))
                    duration = int(45 + km / 820 * 60 + rng.randint(-10, 10))
                    dep_utc = dep.replace(tzinfo=o_tz).astimezone(timezone.utc)
                    arr = (dep_utc + timedelta(minutes=duration)).astimezone(d_tz).replace(tzinfo=None)
                    price = int((2800 + km * 4.2) * weekend * rng.uniform(0.85, 1.3) / 10) * 10
                    seats = rng.randint(0, 3) if rng.random() < 0.06 else rng.randint(6, 40)
                    refundable = rng.random() < 0.25
                    if arr.date() != dep.date():
                        continue  # keep the model simple: no overnight flights (see ASSUMPTIONS.md)
                    flights.append(Flight(
                        id=f"F-{origin}{dest}-{day:%m%d}-{slot}", origin=origin, dest=dest,
                        dep_local=dep, arr_local=arr, duration_min=duration, price=price,
                        seats_left=seats, refundable=refundable))
    return flights


def _make_hotels(rng: random.Random, days: list[date], rows: list = _CITIES) -> list[Hotel]:
    hotels: list[Hotel] = []
    for code, name, *_rest, base, _peak, _tags in [(c[0], c[1], *c[2:8], c[8], c[9], c[10]) for c in rows]:
        if code == "DEL":
            continue
        for idx, stars in enumerate((3, 4, 4, 5)):
            non_ref, lcd, kind = _POLICIES[(idx + rng.randint(0, 3)) % 4]
            rate, rooms = {}, {}
            for day in days:
                weekend = 1.15 if day.weekday() in (4, 5) else 1.0
                rate[day.isoformat()] = int(base * _STAR_FACTOR[stars] * weekend * rng.uniform(0.9, 1.1) / 10) * 10
                rooms[day.isoformat()] = rng.randint(0, 1) if rng.random() < 0.08 else rng.randint(2, 9)
            hotels.append(Hotel(
                id=f"H-{code}-{idx}", city=code, name=f"Hotel {_HOTEL_ADJ[idx]} {name}", stars=stars,
                checkin_time=time(_CHECKIN_H[idx]), checkout_time=time(11 if idx % 2 == 0 else 12),
                room_type="Family" if _HOTEL_OCC[idx] == 4 else "Double", max_occupancy=_HOTEL_OCC[idx],
                rate=rate, rooms=rooms, non_refundable=non_ref, lcd_days_before=lcd, penalty_kind=kind))
    return hotels


def _make_transfers(rng: random.Random, rows: list = _CITIES) -> list[Transfer]:
    return [Transfer(city=c[0], price=rng.randrange(1500, 3600, 100), duration_min=rng.randint(30, 70))
            for c in rows]


def _make_activities(rng: random.Random, rows: list = _CITIES) -> list[Activity]:
    acts: list[Activity] = []
    for code, name, *_r, tags in [(c[0], c[1], c[10]) for c in rows]:
        if code == "DEL":
            continue
        for i in range(8):
            tag = tags[i % len(tags)]
            closed = 0 if tag == "museums" else rng.randint(0, 6)
            acts.append(Activity(
                id=f"A-{code}-{i}", city=code, name=f"{name} {tag} experience {i + 1}", tag=tag,
                duration_min=rng.choice(_ACT_DURATIONS), price=rng.randrange(800, 6100, 100),
                open_weekdays=[d for d in range(7) if d != closed], open_from=time(rng.choice((9, 10))),
                open_to=time(rng.choice((17, 18, 19))), booking_cutoff_days=3 if tag == "cooking" else rng.randint(1, 2)))
    return acts


def generate(seed: int = DEFAULT_SEED, start: date = DEFAULT_START, end: date = DEFAULT_END) -> Inventory:
    rng = random.Random(seed)
    cities = _make_cities()
    by_code = {c.code: c for c in cities}
    days = _days(start, end)
    flights, hotels = _make_flights(rng, by_code, days), _make_hotels(rng, days)
    transfers, activities = _make_transfers(rng), _make_activities(rng)

    # the world cities, from their own stream: the original 13 above are exactly as they were
    world_rng = random.Random(f"{seed}:world")
    world = _make_cities(_WORLD_CITIES)
    by_code |= {c.code: c for c in world}
    flights += _make_flights(world_rng, by_code, days, _WORLD_LINKS)
    hotels += _make_hotels(world_rng, days, _WORLD_CITIES)
    transfers += _make_transfers(world_rng, _WORLD_CITIES)
    activities += _make_activities(world_rng, _WORLD_CITIES)
    return Inventory(
        seed=seed, synthetic=True, currency="INR", window_start=start, window_end=end, cities=cities + world,
        flights=flights, hotels=hotels, transfers=transfers, activities=activities)
