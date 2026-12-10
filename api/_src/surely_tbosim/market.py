"""The simulated market behind the mock TBO APIs: live prices that move with time, and the
post-booking "life" of every booked item (schedule changes, cancellations, hotel reconfirmation).

Everything is a deterministic function of the seed, the item and the simulated date, so the same
time-machine run always tells the same story. Nothing here is real TBO data; prices are
illustrative and derived from the synthetic inventory's list prices.
"""

from __future__ import annotations

import hashlib
import math
import random
from datetime import date, datetime, timedelta

from surely_models import Flight, Hotel

SEED = 20261107


def unit(*parts: object) -> float:
    """A stable pseudo-random number in [0, 1) for the given key."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def _week(d: date) -> int:
    return d.toordinal() // 7


def flight_fare(f: Flight, asof: date) -> int:
    """Live fare per passenger. Cheaper far out, rising in the last three weeks, with weekly noise."""
    days = max((f.dep_local.date() - asof).days, 0)
    curve = 0.94 + 0.30 * math.exp(-days / 21)
    noise = 1 + 0.06 * (2 * unit("fare", f.id, _week(asof)) - 1)
    return int(round(f.price * curve * noise, -1))


def hotel_night(h: Hotel, night: date, asof: date, *, deals: bool = True) -> int:
    """Live rate for one room-night. Weekly noise, a slow rise close in, and occasional deal weeks
    (the hotel pushing unsold rooms) when the rate drops by about a fifth."""
    base = h.rate[night.isoformat()]
    days = max((night - asof).days, 0)
    curve = 0.97 + 0.12 * math.exp(-days / 30)
    noise = 1 + 0.08 * (2 * unit("rate", h.id, _week(asof)) - 1)
    deal = 0.80 if deals and unit("deal", h.id, _week(asof)) < 0.12 and days > 10 else 1.0
    return int(round(base * curve * noise * deal, -1))


def hotel_stay_total(h: Hotel, check_in: date, check_out: date, rooms: int, asof: date, *, deals: bool = True) -> int:
    nights = [check_in + timedelta(i) for i in range((check_out - check_in).days)]
    return sum(hotel_night(h, n, asof, deals=deals) for n in nights) * rooms


def is_deal(h: Hotel, asof: date) -> bool:
    return unit("deal", h.id, _week(asof)) < 0.12


# ---- post-booking life -----------------------------------------------------------------------

SCHEDULE_DELTAS = [-90, -60, -40, 35, 55, 80, 120, 170]


def _between(rng: random.Random, start: datetime, end: datetime) -> datetime:
    if end <= start:
        return start
    span = (end - start).total_seconds()
    t = start + timedelta(seconds=rng.random() * span)
    return t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


def flight_life(booking_id: str, f: Flight, booked_at: datetime) -> list[dict]:
    """What the airline will do to this booked flight between booking and departure.
    Long lead times make schedule changes common; outright cancellations are rarer."""
    rng = random.Random(f"{SEED}|life|{booking_id}|{f.id}")
    dep = f.dep_local
    window = (booked_at + timedelta(days=5), dep - timedelta(days=4))
    r = rng.random()
    if r < 0.30:
        delta = rng.choice(SCHEDULE_DELTAS)
        # keep the flight on its calendar day: a retime, not a new date
        new_dep = dep + timedelta(minutes=delta)
        if new_dep.date() != dep.date():
            delta = -delta
        return [{"kind": "schedule_change", "at": _between(rng, *window).isoformat(), "delta_min": delta}]
    if r < 0.33:
        return [{"kind": "flight_cancelled", "at": _between(rng, *window).isoformat()}]
    return []


def hotel_life(booking_id: str, h: Hotel, check_in: date, booked_at: datetime) -> list[dict]:
    """Hotels confirm the booking again about a week before arrival; a few fail to, and a few
    overbook and cancel on the supplier side."""
    rng = random.Random(f"{SEED}|life|{booking_id}|{h.id}")
    arrive = datetime.combine(check_in, datetime.min.time())
    out: list[dict] = []
    r = rng.random()
    if r < 0.05:
        out.append({"kind": "supplier_cancelled", "at": _between(rng, arrive - timedelta(days=25), arrive - timedelta(days=3)).isoformat()})
    reconfirm_at = (arrive - timedelta(days=7)).replace(hour=10).isoformat()
    if r >= 0.05 and rng.random() < 0.07:
        out.append({"kind": "reconfirmation_failed", "at": reconfirm_at})
    else:
        out.append({"kind": "reconfirmed", "at": reconfirm_at})
    return out
