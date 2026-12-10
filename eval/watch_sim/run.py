"""Post-booking simulation: a book of trips bought months ahead, watched by Surely until everyone is home.

  uv run --package surely-eval python -m watch_sim.run              # 60 trips, writes eval/reports/watch_sim.*
  uv run --package surely-eval python -m watch_sim.run --trips 12   # quick check

Everything is SIMULATED. Trips come from the impact simulation's seeded generator; the mock TBO
platform gives every booked flight and hotel a seeded "life" (airline retimes and cancellations,
hotels overbooking or failing to reconfirm) and moves prices week by week. Surely books through the
TBO-shaped APIs, polls on its risk-based cadence, and every fix it proposes is accepted, as an agent
following Surely's advice would. Nothing here is real TBO data or real TBO behaviour.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from impact_sim.trips import booked_budget, generate_trips
from surely_tbosim.app import app as tbo_app
from surely_solver.app import get_engine
from surely_solver.watch.client import TBOClient
from surely_solver.watch.engine import Watch
from surely_solver.watch.engine import _money as rupees
from surely_solver.watch.policy import PlatformRules
from surely_solver.watch.store import Store

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "eval" / "reports"
SEED = 20261204
FIRST_BOOKING = date(2026, 11, 20)
LAST_BOOKING = date(2027, 2, 28)
END = date(2027, 7, 1)
KIND_OF = {"schedule_change": {"schedule_change", "connection_broken"}, "flight_cancelled": {"flight_cancelled"},
           "supplier_cancelled": {"supplier_cancelled"}, "reconfirmation_failed": {"reconfirmation_failed"}}


UPGRADE_TAKE_RATE = 1 / 3  # assumption A-TW-5: a third of travellers accept a premium room on offer


def _decide_all(w: Watch) -> None:
    for i in w.issues():
        if i["status"] == "open" and i["kind"] == "upgrade_offer":
            take = random.Random(f"{SEED}|{i['id']}").random() < UPGRADE_TAKE_RATE
            try:
                w.approve(i["id"], decided_by="traveller") if take else w.dismiss(i["id"])
            except Exception:  # noqa: BLE001 - the deal can be gone by the time the traveller answers (marked expired)
                pass
            continue
        if i["status"] == "open" and i["options"] and i["options"][0] in ("apply", "rebook", "keep", "accept"):
            try:
                w.approve(i["id"])
            except Exception as exc:  # noqa: BLE001 - a failed fix is recorded, the run continues
                i["status"] = "failed"
                i["error"] = str(exc)
                w.store.put("issue", i["id"], i)


def main(n_trips: int) -> dict:
    eng = get_engine()
    w = Watch(get_engine, TBOClient(http=TestClient(tbo_app)), Store())
    w.reset()
    w.tbo.sim_config(seeded_life=True)
    w.set_rules(PlatformRules())
    rng = random.Random(SEED)
    span = (LAST_BOOKING - FIRST_BOOKING).days
    requests = generate_trips(n_trips)
    plans = []
    for req in requests:
        res = eng.plan(req.spec, time_limit=1.5)
        if res.itineraries:
            itn = res.itineraries[0]
            spec = req.spec.model_copy(update={"budget": booked_budget(itn.total_cost)})
            plans.append((FIRST_BOOKING + timedelta(days=rng.randint(0, span)), req.trip_id, spec, itn))
    plans.sort(key=lambda p: p[0])
    w.tbo.sim_set(datetime.combine(FIRST_BOOKING, datetime.min.time()).replace(hour=9))
    started = time.perf_counter()
    booked = failed_bookings = 0
    for when, tid, spec, itn in plans:
        gap = (when - w.now().date()).days
        if gap > 0:
            w.advance(gap)
            _decide_all(w)
        try:
            w.book(spec, itn, name=f"Traveller {tid}")
            booked += 1
        except Exception:  # noqa: BLE001 - e.g. a fare no longer offered at booking time
            failed_bookings += 1
    while w.now().date() < END:
        w.advance(1)
        _decide_all(w)
    seconds = round(time.perf_counter() - started, 1)
    return summarise(w, n_trips, booked, failed_bookings, seconds)


def summarise(w: Watch, requested: int, booked: int, failed_bookings: int, seconds: float) -> dict:
    trips, issues = w.trips(), w.issues()
    by_booking = {}
    for t in trips:
        for it in t["items"]:
            by_booking[(it["kind"], it["booking_id"])] = (t, it)
    events = w.tbo.sim_events()["events"]
    lags, before_it_mattered, moot, missed = [], 0, 0, []
    for e in events:
        product = "flight" if e["product"] == "air" else "stay"
        if e["kind"] in ("reconfirmed",):
            continue
        hit = by_booking.get((product, e["booking_id"]))
        if hit is None:
            continue
        t, it = hit
        at = datetime.fromisoformat(e["at"])
        if at.date() > date.fromisoformat(it["date"]):
            continue  # happens after the item was used
        found = [i for i in issues if i["trip_id"] == t["id"] and i["item"] == it["key"] and i["kind"] in KIND_OF[e["kind"]]
                 and datetime.fromisoformat(i["detected_at"]) >= at]
        if not found:
            if it["status"] == "cancelled":
                moot += 1  # the booking had already been replaced (an earlier fix or a price-drop rebook)
            else:
                missed.append(e)
            continue
        det = min(datetime.fromisoformat(i["detected_at"]) for i in found)
        lags.append((det - at).total_seconds() / 86400)
        if det.date() < date.fromisoformat(it["date"]):
            before_it_mattered += 1
    ledger = [e for t in trips for e in t.get("ledger", [])]
    proposals = [i for i in issues if i.get("proposal") and i["proposal"].get("type") == "itinerary"]
    meter = w.meter()
    statuses = {}
    for i in issues:
        statuses[i["status"]] = statuses.get(i["status"], 0) + 1
    out = {
        "simulated": True, "seed": SEED, "trips_requested": requested, "trips_booked": booked,
        "bookings_failed": failed_bookings, "seconds": seconds,
        "window": {"first_booking": FIRST_BOOKING.isoformat(), "last_booking": LAST_BOOKING.isoformat(), "end": END.isoformat()},
        "booked_value": sum(e["amount"] for e in ledger if e["kind"] == "paid" and e["note"].startswith("booked")),
        "events": {"supplier_events": len(lags) + len(missed), "detected": len(lags), "missed": len(missed),
                   "moot_already_rebooked": moot, "detected_before_service_date": before_it_mattered,
                   "lag_days_median": round(statistics.median(lags), 1) if lags else None,
                   "lag_days_p90": round(sorted(lags)[int(0.9 * (len(lags) - 1))], 1) if lags else None,
                   "lag_days_max": round(max(lags), 1) if lags else None},
        "issues": {"total": len(issues), "by_kind": {k: sum(i["kind"] == k for i in issues) for k in sorted({i["kind"] for i in issues})},
                   "by_status": statuses,
                   "handled_automatically": sum(i["status"] == "auto_applied" for i in issues),
                   "needed_a_person": sum(i["status"] in ("approved", "open", "failed", "dismissed") for i in issues),
                   "needed_an_agent": sum(i["status"] in ("approved", "open", "failed", "dismissed") and i["needs"] == "agent" for i in issues),
                   "traveller_choices": sum(i["needs"] == "traveller" and i["status"] != "superseded" for i in issues),
                   "trips_with_an_issue": len({i["trip_id"] for i in issues if i["kind"] != "deadline"})},
        "fixes": {"proposed": len(proposals),
                  "proved": sum(i["proposal"]["proof"]["passed"] for i in proposals),
                  "applied": sum(i["status"] == "approved" for i in proposals),
                  "failed": sum(i["status"] == "failed" for i in issues),
                  "penalties_paid": sum(e["amount"] for e in ledger if e["kind"] == "penalty"),
                  "cancel_refund_penalties_avoided": sum(i["money"].get("cancel_refund_penalties", 0) for i in proposals
                                                         if i["status"] == "approved")},
        "money_found": {"price_drop_rebooks": sum(1 for i in issues if i["kind"] == "price_drop" and i["status"] in ("approved", "auto_applied")),
                        "savings_captured": sum(e["amount"] for e in ledger if e["kind"] == "saving"),
                        "upgrade_offers": sum(i["kind"] == "upgrade_offer" for i in issues),
                        "upgrades_sold": sum(i["kind"] == "upgrade_offer" and i["status"] == "approved" for i in issues),
                        "upsell_value": sum(e["amount"] for e in ledger if e["kind"] == "upsell"),
                        "agent_markup": sum(e["amount"] for e in ledger if e["kind"] == "agent_markup")},
        "api_calls": meter,
        "trips_completed": sum(t["status"] == "completed" for t in trips),
    }
    split = w.rules.split(out["money_found"]["savings_captured"])
    out["money_found"]["split"] = split
    return out


def write(report: dict) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "watch_sim.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    e, i, f, m, a = report["events"], report["issues"], report["fixes"], report["money_found"], report["api_calls"]
    md = f"""# Post-booking simulation (SIMULATED)

{report['trips_booked']} synthetic trips booked through the mock TBO APIs between {report['window']['first_booking']} and
{report['window']['last_booking']} (departures in June 2027), watched by Surely until {report['window']['end']}.
Supplier events come from the mock platform's seeded "life" for each booking; every fix Surely proposed
was accepted, and a third of upgrade offers (seeded) were taken. Seed {report['seed']}. Nothing here is real TBO data or behaviour.

| What we measured | Result |
|---|---|
| Supplier events that hit a live booking | {e['supplier_events']} |
| Detected by Surely | {e['detected']} ({e['detected_before_service_date']} before the flight or check-in date), missed {e['missed']} |
| Time to detection | median {e['lag_days_median']} days, 90th percentile {e['lag_days_p90']}, max {e['lag_days_max']} |
| Issues raised | {i['total']}: {', '.join(f"{k} {v}" for k, v in i['by_kind'].items())} |
| Handled automatically (platform rules) | {i['handled_automatically']} |
| Needed an agent | {i['needed_an_agent']} |
| Offers made in the traveller's app | {i['traveller_choices']} |
| Fixes proposed / proved by the checker / applied | {f['proposed']} / {f['proved']} / {f['applied']} |
| Penalties paid on applied fixes | {rupees(f['penalties_paid'])} |
| Penalties cancel-and-refund would have paid on the same trips | {rupees(f['cancel_refund_penalties_avoided'])} |
| Price drops rebooked | {m['price_drop_rebooks']}, saving {rupees(m['savings_captured'])} (traveller {rupees(m['split']['traveller'])}, agent {rupees(m['split']['agent'])}, platform {rupees(m['split']['platform'])}) |
| Premium upgrades offered / accepted | {m['upgrade_offers']} / {m['upgrades_sold']}: {rupees(m['upsell_value'])} of extra spend on premium rooms, agent markup {rupees(m['agent_markup'])} |
| Monitoring API calls | Surely {a['surely']['calls']:,} vs {a['check_daily']['calls']:,} checking daily ({a['saved_pct']}% fewer) |
| Illustrative monitoring cost | Surely {rupees(round(a['surely']['cost_inr']))} vs {rupees(round(a['check_daily']['cost_inr']))} |

Per-call costs are illustrative (₹{a['unit_cost_inr']['status']} per booking-detail call, ₹{a['unit_cost_inr']['search']} per search);
real TBO API pricing is contractual and not public. "Moot" events ({e['moot_already_rebooked']}) hit bookings Surely had already
replaced. Run time {report['seconds']} s.
"""
    (REPORT_DIR / "watch_sim.md").write_text(md, encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trips", type=int, default=60)
    rep = main(ap.parse_args().trips)
    write(rep)
    print(json.dumps(rep, indent=2))
