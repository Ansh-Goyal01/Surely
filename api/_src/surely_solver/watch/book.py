"""An agency's book: many trips booked months ahead, watched together.

The demo family's trip is scripted; these trips are not. The mock TBO platform gives each of their
bookings its own seeded "life" (retimes, cancellations, overbooking, failed reconfirmations, moving
prices), so the control tower shows what a real Monday morning across a book of trips looks like.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from surely_solver.samples import make_spec
from surely_solver.watch.engine import Watch

FAMILIES = ["Sharma", "Iyer", "Kapoor", "Reddy", "Banerjee", "Nair", "Gupta", "Menon", "Joshi", "Bhatia", "Rao", "Chopra",
            "Pillai", "Desai", "Kulkarni", "Saxena", "Malhotra", "Agarwal", "Bose", "Verma", "Khanna", "Shetty", "Mehta", "Sinha"]
AGENTS = ["Riya, Wanderlust Travels", "Arjun, Skyline Holidays", "Meera, Globe Trotters Pune"]
ROUTES = [("PAR", "ROM"), ("ROM", "FLR", "VCE"), ("BCN", "PAR"), ("AMS", "PAR"), ("VIE", "PRG"), ("PAR", "BCN", "ROM"),
          ("FLR", "ROM"), ("PRG", "VIE", "BUD"), ("LIS", "BCN"), ("AMS", "BER"), ("ROM", "BCN"), ("PAR", "AMS", "BER")]
INTERESTS = [("museums",), ("food",), ("museums", "food"), ("history",), ("architecture", "food")]
SEED = 20261209


def seed_agency_book(w: Watch, n: int = 18, *, seed: int = SEED) -> dict:
    """Plan and book n trips through the TBO APIs at the current simulated date, with seeded supplier
    events switched on for them. Routes the planner cannot satisfy are skipped."""
    rng = random.Random(seed)
    cat = w.engine.cat
    w.tbo.sim_config(seeded_life=True)
    booked, skipped = [], 0
    try:
        for k in range(n * 2):
            if len(booked) >= n:
                break
            route = tuple(c for c in rng.choice(ROUTES) if c in cat.city)
            if not route:
                continue
            spec = make_spec(route, nights=rng.randint(4, 3 * len(route) + 2), adults=rng.choice([1, 2, 2, 2, 3, 4]),
                             depart=date(2027, 6, 2) + timedelta(days=rng.randint(0, 16)), budget=900_000,
                             interests=rng.choice(INTERESTS), min_stars=rng.choice([3, 3, 4]))
            plan = w.engine.plan(spec, time_limit=1.0)
            if not plan.itineraries:
                skipped += 1
                continue
            itn = plan.itineraries[0]
            spec = spec.model_copy(update={"budget": int(itn.total_cost * 1.15)})
            try:
                t = w.book(spec, itn, name=f"{FAMILIES[k % len(FAMILIES)]} family" if itn.travellers > 1
                           else f"{FAMILIES[k % len(FAMILIES)]} (solo)", agent=AGENTS[k % len(AGENTS)])
                booked.append(t["id"])
            except Exception:  # noqa: BLE001 - a fare gone at booking time: skip it like an agent would
                skipped += 1
    finally:
        w.tbo.sim_config(seeded_life=False)
    return {"booked": booked, "skipped": skipped}
