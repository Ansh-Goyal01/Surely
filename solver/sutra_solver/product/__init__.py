"""Phase 7 product layer ("one-stop trip workspace") built ON TOP of the verified core.

Nothing here changes the frozen schemas (TripSpec, Itinerary, ProofCard, RepairProposal) or the planner used by the
saved evaluation reports. New concepts (Brief, DayPlan, costs, comparison, facts) live in this package; every plan
still goes through the independent checker. Bookable facts come from the (synthetic) inventory and the solver;
real-world facts come only from `facts/` with a named source and a last-checked date (D-027).
"""
