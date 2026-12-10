"""Property tests: random requests in, the independent checker must accept every plan out."""

from datetime import date

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from surely_solver.samples import make_spec

CITIES = ["PAR", "ROM", "FLR", "BCN", "AMS", "PRG", "VIE", "IST"]


@st.composite
def requests(draw):
    chosen = draw(st.lists(st.sampled_from(CITIES), min_size=2, max_size=4, unique=True))
    nights = draw(st.integers(min_value=len(chosen) * 2, max_value=len(chosen) * 3))
    return make_spec(
        chosen, nights=nights,
        adults=draw(st.integers(1, 4)), children=draw(st.integers(0, 2)),
        depart=date(2027, 6, draw(st.integers(3, 14))),
        flex=draw(st.integers(0, 2)),
        budget=draw(st.integers(150_000, 900_000)),
        interests=draw(st.lists(st.sampled_from(["museums", "food", "history", "nightlife"]), max_size=2)),
        min_stars=draw(st.integers(0, 4)),
        pace=draw(st.sampled_from(["relaxed", "moderate", "packed"])),
    )


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(requests())
def test_every_plan_returned_for_a_random_request_passes_the_checker(engine, spec):
    resp = engine.plan(spec, time_limit=0.4, relax=False)

    assert resp.invalid == 0
    for itn in resp.itineraries:
        assert itn.proof and itn.proof.passed, [c.detail for c in itn.proof.checks if not c.passed]
