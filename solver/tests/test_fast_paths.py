"""The latency optimisations must not change what is correct: pruning, fixed variables, the repair window,
tied items and the cached disrupted inventory."""

from datetime import date

from ortools.sat.python import cp_model
from surely_solver.catalog import Catalog
from surely_solver.disruption import Disruption, affected_items, apply_disruption
from surely_solver.planner import PRUNED_ACTIVITIES, PRUNED_HOTELS, _Build, plan
from surely_solver.repair import WINDOW_MARGIN, affected_window, tied_items
from surely_solver.samples import make_spec
from surely_solver.utility import Weights

PARIS_CLOSED = Disruption(kind="city_closed", city="PAR", start=date(2027, 6, 15), end=date(2027, 6, 17),
                          at=date(2027, 6, 10))


def _booking_through_paris(engine):
    """Paris and Amsterdam, 3 nights each from 13 June: in either order the Paris stay overlaps the closure."""
    spec = make_spec(("PAR", "AMS"), nights=6, depart=date(2027, 6, 13), budget=2_000_000, min_city_nights=3)
    out = plan(spec, engine.cat, "cheapest", time_limit=5.0)
    assert out.itinerary is not None
    return spec, out.itinerary


def test_pruning_shrinks_the_model_and_keeps_required_activities(engine):
    spec = make_spec(("PAR", "ROM", "BCN", "AMS"), nights=10, budget=2_000_000, required_activity_tags=["museums"])
    full, pruned = _Build(spec, engine.cat, Weights(), None), _Build(spec, engine.cat, Weights(), None, prune=True)
    full.build_constraints()
    pruned.build_constraints()
    assert len(pruned.y) < len(full.y) and len(pruned.act) < len(full.act) and len(pruned.z) <= len(full.z)
    for c in spec.cities:
        assert sum(1 for h in pruned.z if engine.cat.hotel[h].city == c.code) <= PRUNED_HOTELS
        kept = pruned._candidate_activities(c.code)
        assert len(kept) >= min(PRUNED_ACTIVITIES, len(engine.cat.activities_by_city[c.code]))
        museums = [a for a in engine.cat.activities_by_city[c.code] if a.tag == "museums"]
        assert all(a in kept for a in museums)  # a required tag is never pruned away


def test_a_pruned_plan_passes_the_independent_checker(engine):
    spec = make_spec(("PAR", "ROM", "BCN"), nights=8, budget=2_000_000)
    out = plan(spec, engine.cat, "cheapest", time_limit=5.0, prune=True)
    assert out.itinerary is not None
    assert engine.checker.check(out.itinerary, spec).passed


def test_infeasible_is_only_concluded_from_the_full_candidate_set(engine):
    resp = engine.plan(make_spec(("PAR", "ROM", "BCN"), nights=8, budget=1_000), relax=False)
    assert resp.status == "infeasible"
    assert any(k.startswith("full_") for k in resp.timings.stages)  # the unpruned model was solved too


def test_fix_sets_the_domain_not_a_constraint(engine):
    b = _Build(make_spec(("ROM", "BCN"), nights=4), engine.cat, Weights(), None)
    x, y = b.m.new_bool_var("x"), b.m.new_bool_var("y")
    b.m.add(x + y == 1)
    before = len(b.m.proto.constraints)
    b.fix(x, 1)
    assert len(b.m.proto.constraints) == before
    solver = cp_model.CpSolver()
    assert solver.solve(b.m) in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    assert solver.value(x) == 1 and solver.value(y) == 0


def test_flights_out_of_a_closed_city_are_tied_never_locked(engine):
    _spec, itn = _booking_through_paris(engine)
    affected = set(affected_items(itn, PARIS_CLOSED, engine.cat))
    paris = next(s for s in itn.stays if s.city == "PAR")
    assert paris.hotel_id in affected
    leaving = [leg.flight_id for leg in itn.flights if leg.origin == "PAR" and leg.dep_local.date() == paris.check_out]
    assert leaving and set(leaving) <= tied_items(itn, affected)


def test_the_repair_window_covers_every_affected_date(engine):
    _spec, itn = _booking_through_paris(engine)
    affected = set(affected_items(itn, PARIS_CLOSED, engine.cat))
    first, last = affected_window(itn, affected, PARIS_CLOSED)
    paris = next(s for s in itn.stays if s.city == "PAR")
    assert first <= min(paris.check_in, PARIS_CLOSED.start) - WINDOW_MARGIN
    assert last >= max(paris.check_out, PARIS_CLOSED.end) + WINDOW_MARGIN


def test_a_window_repair_still_passes_the_checker(engine):
    spec, itn = _booking_through_paris(engine)
    resp = engine.repair(spec, itn, PARIS_CLOSED)
    assert resp.status == "ok" and resp.proposal is not None
    assert resp.proposal.proof is not None and resp.proposal.proof.passed
    assert all(s.city != "PAR" or s.check_out <= PARIS_CLOSED.start or s.check_in > PARIS_CLOSED.end
               for s in resp.proposal.itinerary.stays)


def test_the_disrupted_inventory_is_built_once_per_disruption(inv):
    cat = Catalog(inv)
    key = PARIS_CLOSED.model_dump_json(exclude={"at", "note"})
    first = cat.derived(key, lambda i: apply_disruption(i, PARIS_CLOSED))
    assert cat.derived(key, lambda i: apply_disruption(i, PARIS_CLOSED)) is first
    some = next(iter(first.ts))
    assert first.ts[some] == cat.ts[some]  # time-zone conversions reused from the parent
    assert len(first.inv.flights) < len(inv.flights)  # flights into the closed city on closed days are gone
