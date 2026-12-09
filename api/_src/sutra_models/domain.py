"""Inventory entities (what a supplier sells). Types only: no constraint logic lives here."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class City(Frozen):
    code: str
    name: str
    country: str
    tz: str
    lat: float
    lon: float
    mct_minutes: int  # minimum connection time at this airport
    hub: bool = False  # connections allowed here
    season: dict[int, int]  # month -> 0..10 seasonality score (synthetic)
    tags: list[str]  # interests the city is good for


class Flight(Frozen):
    id: str
    origin: str
    dest: str
    dep_local: datetime  # naive, local time at origin
    arr_local: datetime  # naive, local time at destination
    duration_min: int
    price: int  # per passenger
    seats_left: int
    refundable: bool


class Hotel(Frozen):
    id: str
    city: str
    name: str
    stars: int
    checkin_time: time
    checkout_time: time
    room_type: str
    max_occupancy: int
    rate: dict[str, int]  # ISO date -> price per room per night
    rooms: dict[str, int]  # ISO date -> rooms available
    non_refundable: bool
    lcd_days_before: int  # free cancellation until this many days before check-in
    penalty_kind: Literal["first_night", "full"]  # applied after the LCD


class Transfer(Frozen):
    city: str
    price: int  # per vehicle, one way
    duration_min: int


class Activity(Frozen):
    id: str
    city: str
    name: str
    tag: str
    duration_min: int
    price: int  # per person
    open_weekdays: list[int]  # 0 = Monday
    open_from: time
    open_to: time
    booking_cutoff_days: int  # cannot be booked fewer days than this before the date


class Inventory(Frozen):
    seed: int
    synthetic: bool = True
    currency: str = "INR"
    window_start: date
    window_end: date
    cities: list[City]
    flights: list[Flight]
    hotels: list[Hotel]
    transfers: list[Transfer]
    activities: list[Activity]
