"""The impact-sim arithmetic is pure, so it is tested without any solver: every reported number is a sum,
count or percentile of the per-trip rows (honesty rule 1)."""

from impact_sim.summary import aggregate, percentile, policy_totals
from impact_sim.trips import booked_budget, generate_trips


def _cell(retained, gtv, pen, extra, changed):
    return {"retained": retained, "gtv_retained": gtv, "penalties": pen, "extra_cost": extra, "changed": changed}


def _row(trip_id, cost, cancel_pen, status="ok", seconds=1.0, proposal=0.8, surely=None):
    lost = _cell(0, 0, cancel_pen, cancel_pen, 6)
    return {"trip_id": trip_id, "original_cost": cost, "cancel_penalty": cancel_pen, "status": status,
            "seconds": seconds, "proposal_seconds": proposal,
            "policies": {"cancel_refund": lost, "manual_rebook": lost, "surely_repair": surely or lost}}


ROWS = [
    _row("T001", 100_000, 40_000, surely=_cell(1, 100_000, 10_000, 15_000, 3), proposal=0.5, seconds=1.0),
    _row("T002", 200_000, 60_000, surely=_cell(1, 180_000, 20_000, 30_000, 4), proposal=1.5, seconds=2.0),
    _row("T003", 100_000, 30_000, status="infeasible", proposal=0.0, seconds=3.0),
]


def test_policy_totals_use_original_value_as_the_denominator():
    totals = policy_totals(ROWS, "surely_repair")

    assert totals["trips_retained"] == 2
    assert totals["pct_trips_retained"] == 66.7
    assert totals["gtv_retained"] == 280_000
    assert totals["pct_gtv_retained"] == 70.0  # 280k of 400k at risk


def test_penalties_avoided_are_measured_against_cancel_and_refund():
    totals = policy_totals(ROWS, "surely_repair")

    # cancel and refund pays 130k; Surely pays 10k + 20k + the 30k a failed repair falls back to
    assert totals["penalties_paid"] == 60_000
    assert totals["penalties_avoided_vs_cancel"] == 70_000


def test_cancel_and_refund_retains_nothing():
    totals = policy_totals(ROWS, "cancel_refund")

    assert totals["trips_retained"] == 0 and totals["gtv_retained"] == 0
    assert totals["penalties_avoided_vs_cancel"] == 0


def test_timing_percentiles_use_only_solved_repairs():
    scenario = {"seed": 1, "description": "x", "detected_on": "2027-06-10"}

    data = aggregate(ROWS, trips_total=10, unaffected=7, manual_minutes=45, scenario=scenario)

    assert data["trips_affected"] == 3 and data["repair_statuses"] == {"infeasible": 1, "ok": 2}
    assert data["time_to_proposal_s"]["max"] == 1.5  # the infeasible row's 0.0 is excluded
    assert data["manual_time_to_quote_min"] == {"measured": False, "assumed": 45, "assumption": "A-IMP-2"}
    assert data["simulated"] is True


def test_percentile_of_nothing_is_zero_not_an_error():
    assert percentile([], 0.95) == 0.0


def test_trips_are_seeded_and_start_inside_the_inventory_month():
    a, b = generate_trips(30), generate_trips(30)

    assert [t.spec for t in a] == [t.spec for t in b]
    assert all(t.spec.depart_earliest.month in (5, 6) for t in a)  # flex can reach back into 31 May
    assert len({t.trip_id for t in a}) == 30


def test_booked_budget_adds_headroom_and_rounds_up_to_a_thousand():
    assert booked_budget(100_000) == 115_000
    assert booked_budget(100_001) == 116_000
