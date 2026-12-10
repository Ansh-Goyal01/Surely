"""Map data (spec 3.6): flight arcs, hotel pins and numbered activity pins for the trip, as plain JSON.

The web app draws it on a street map (keyless Esri or OpenStreetMap tiles) over Natural Earth country outlines, which
stay visible offline. City positions are real; named attractions are at their real locations; hotels and unnamed
activities are at illustrative positions inside the city (the inventory is synthetic).
"""

from __future__ import annotations

from datetime import timedelta

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.product.labels import Labeler


class MapCity(BaseModel):
    code: str
    name: str
    lat: float
    lon: float
    nights: int
    first_day: int


class Arc(BaseModel):
    flight_id: str
    origin: str
    dest: str
    day: int
    label: str


class Pin(BaseModel):
    id: str
    kind: str  # hotel | activity
    city: str
    lat: float
    lon: float
    label: str
    day: int | None = None
    order: int | None = None
    real: bool = False  # True when the pin is at the attraction's real location


class MapData(BaseModel):
    cities: list[MapCity]
    arcs: list[Arc]
    pins: list[Pin]
    home: MapCity
    note: str


def build_map(itn: Itinerary, cat: Catalog, lab: Labeler) -> MapData:
    first = min(g.dep_local.date() for g in itn.flights)
    day_no = lambda d: (d - first).days + 1  # noqa: E731
    stays = sorted(itn.stays, key=lambda s: s.check_in)
    cities = [MapCity(code=s.city, name=lab.city_name(s.city), lat=cat.city[s.city].lat, lon=cat.city[s.city].lon,
                      nights=(s.check_out - s.check_in).days, first_day=day_no(s.check_in)) for s in stays]
    origin = itn.flights[0].origin if itn.flights else stays[0].city
    home = MapCity(code=origin, name=lab.city_name(origin), lat=cat.city[origin].lat, lon=cat.city[origin].lon, nights=0, first_day=1)
    arcs = [Arc(flight_id=g.flight_id, origin=g.origin, dest=g.dest, day=day_no(g.dep_local.date()),
                label=f"{lab.city_name(g.origin)} → {lab.city_name(g.dest)}") for g in sorted(itn.flights, key=lambda g: g.dep_local)]
    pins: list[Pin] = []
    for s in stays:
        lat, lon = lab.position("hotel", s.hotel_id, s.city)
        pins.append(Pin(id=s.hotel_id, kind="hotel", city=s.city, lat=lat, lon=lon, label=lab.hotel_name(s.hotel_id)))
    for n, a in enumerate(sorted(itn.activities, key=lambda a: a.start_local), start=1):
        (lat, lon), real = lab.map_position("activity", a.activity_id, a.city)
        pins.append(Pin(id=a.activity_id, kind="activity", city=a.city, lat=lat, lon=lon, label=lab.activity_name(a.activity_id),
                        day=day_no(a.day), order=n, real=real))
    return MapData(cities=cities, arcs=arcs, pins=pins, home=home,
                   note=("City positions are real, and so are named attractions. Hotels and unnamed activities are at "
                         "illustrative positions inside the city: the inventory is synthetic."))
