"""Display layer over the SYNTHETIC inventory: plain-language names, hotel areas, illustrative positions.

The inventory names its activities generically ("Rome museums experience 1"). To read like a trip, a slot may be
shown under the name of a real attraction from `facts/attractions.json`, but only when the real attraction's closing
days are a subset of the slot's synthetic closing days, so Surely never shows an attraction on a day it is really
closed. Prices, times and availability stay synthetic and are labelled so (D-027).

Positions inside a city are illustrative (derived from a hash of the id), used for the schematic map and walking-time
estimates; they are not real coordinates.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

from surely_models import Activity, Hotel

from surely_solver.catalog import Catalog
from surely_solver.product import facts

TAG_NAMES = {
    "museums": "Museum visit", "food": "Food experience", "history": "History tour", "architecture": "Architecture walk",
    "nightlife": "Evening out", "beaches": "Beach afternoon", "temples": "Temple visit", "nature": "Nature outing",
    "shopping": "Shopping outing", "cooking": "Cooking class",
}
HOTEL_AREAS = ["central", "near_transport", "quiet", "central"]  # by hotel index within the city (synthetic)
AREA_TEXT = {"central": "central", "near_transport": "near the station", "quiet": "quiet area", "any": "any area"}
AREA_KM = {"central": (0.1, 0.6), "near_transport": (0.5, 1.2), "quiet": (1.4, 2.4)}  # distance from the centre
ACTIVITY_KM = (0.1, 1.9)
WALK_KMH = 4.5
TRANSIT_KMH = 15.0  # effective, including waiting (assumption A-P7-3)
DETOUR = 1.3  # straight line to street distance (assumption A-P7-3)
WALK_MAX_KM = 2.0  # farther than this and we assume a metro/bus/taxi


def hotel_area(hotel: Hotel) -> str:
    idx = int(hotel.id.rsplit("-", 1)[1])
    return HOTEL_AREAS[idx % len(HOTEL_AREAS)]


@dataclass(frozen=True)
class ActLabel:
    name: str
    real: bool  # a real attraction's name is used (the slot's price/time/availability are still synthetic)
    source_name: str
    source_url: str
    where: tuple[float, float] | None = None  # the real attraction's (lat, lon), for the map pin only


class Labeler:
    def __init__(self, cat: Catalog) -> None:
        self.cat = cat
        self.acts: dict[str, ActLabel] = {}
        pools = facts.attractions()
        for city, acts in cat.activities_by_city.items():
            pool = list(pools.get(city, []))
            for a in sorted(acts, key=lambda x: x.id):
                closed = set(range(7)) - set(a.open_weekdays)
                pick = next((p for p in pool if p["tag"] == a.tag and set(p["closed"]) <= closed), None)
                if pick is not None:
                    pool.remove(pick)
                    where = (pick["lat"], pick["lon"]) if "lat" in pick else None
                    self.acts[a.id] = ActLabel(pick["name"], True, pick["src"], pick["url"], where)
                else:
                    city_name = cat.city[city].name
                    self.acts[a.id] = ActLabel(f"{TAG_NAMES.get(a.tag, a.tag.title())} in {city_name}", False,
                                               "Surely synthetic inventory", "")

    def activity(self, activity_id: str) -> ActLabel:
        return self.acts[activity_id]

    def activity_name(self, activity_id: str) -> str:
        return self.acts[activity_id].name

    def city_name(self, code: str) -> str:
        return self.cat.city[code].name

    def hotel_name(self, hotel_id: str) -> str:
        return self.cat.hotel[hotel_id].name

    def hotel_area(self, hotel_id: str) -> str:
        return hotel_area(self.cat.hotel[hotel_id])

    def map_position(self, kind: str, item_id: str, city: str) -> tuple[tuple[float, float], bool]:
        """Where to draw a pin: a named attraction's real location, otherwise the illustrative position. Only the map
        uses this; travel times between stops keep using `position`, so every plan and its proof stay as they were."""
        label = self.acts.get(item_id) if kind == "activity" else None
        if label is not None and label.where is not None:
            return label.where, True
        return self.position(kind, item_id, city), False

    def position(self, kind: str, item_id: str, city: str) -> tuple[float, float]:
        """An illustrative (lat, lon) inside the city; stable for a given id."""
        c = self.cat.city[city]
        h = hashlib.sha256(f"{kind}:{item_id}".encode()).digest()
        angle = h[0] / 255 * 2 * math.pi
        lo, hi = ACTIVITY_KM
        if kind == "hotel":
            lo, hi = AREA_KM[self.hotel_area(item_id)]
        km = lo + (hi - lo) * h[1] / 255
        dlat = km * math.cos(angle) / 111.32
        dlon = km * math.sin(angle) / (111.32 * math.cos(math.radians(c.lat)))
        return round(c.lat + dlat, 5), round(c.lon + dlon, 5)


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def travel_between(a: tuple[float, float], b: tuple[float, float]) -> tuple[int, str, float]:
    """(minutes, mode, street km) between two points inside a city: walk when close, otherwise public transport."""
    km = distance_km(a, b) * DETOUR
    if km <= WALK_MAX_KM:
        return max(3, round(km / WALK_KMH * 60)), "walk", round(km, 2)
    return max(8, round(km / TRANSIT_KMH * 60)), "transit", round(km, 2)


def activity_of(cat: Catalog, activity_id: str) -> Activity:
    return cat.activity[activity_id]
