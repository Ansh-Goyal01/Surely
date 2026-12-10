"""The scorer must judge by the independent checker only, and handle every LLM failure mode."""

import pytest
from breaking_test.llm import config_from_env
from breaking_test.scoring import counts, extract_json, verdict_for_reply, violations_by_constraint
from surely_checker import Checker
from surely_inventory.tools import load_default
from surely_solver.engine import Engine
from surely_solver.samples import make_spec

SPEC = make_spec(("PAR", "ROM"), nights=5)


@pytest.fixture(scope="module")
def inv():
    return load_default()


@pytest.fixture(scope="module")
def good_plan(inv):
    resp = Engine(inv).plan(SPEC)
    assert resp.status == "ok"
    return resp.itineraries[0]


def test_a_checker_valid_plan_scores_valid(inv, good_plan):
    v = verdict_for_reply(good_plan.model_dump_json(), SPEC, Checker(inv), "feasible")
    assert v.outcome == "valid"


def test_a_plan_with_an_invented_price_scores_invalid_with_the_constraint_id(inv, good_plan):
    cheat = good_plan.model_copy(update={"total_cost": good_plan.total_cost - 5000})
    v = verdict_for_reply(cheat.model_dump_json(), SPEC, Checker(inv), "feasible")
    assert v.outcome == "invalid" and "H12" in v.failed_ids


def test_non_json_and_schema_violations_are_invalid(inv):
    checker = Checker(inv)
    assert verdict_for_reply("Sure! Here is a lovely trip.", SPEC, checker, "feasible").failed_ids == ["SCHEMA"]
    assert verdict_for_reply('{"flights": "none"}', SPEC, checker, "feasible").failed_ids == ["SCHEMA"]


def test_declaring_infeasible_is_correct_only_when_the_request_is_infeasible(inv):
    checker = Checker(inv)
    reply = '```json\n{"infeasible": true, "reason": "budget"}\n```'
    assert verdict_for_reply(reply, SPEC, checker, "infeasible").outcome == "correct_infeasible"
    assert verdict_for_reply(reply, SPEC, checker, "feasible").outcome == "wrong_infeasible"


def test_counts_and_violation_tallies():
    from breaking_test.scoring import Verdict
    vs = [Verdict("valid"), Verdict("invalid", ["H3", "H5"]), Verdict("invalid", ["H3"])]
    assert counts(vs)["valid"] == 1 and counts(vs)["invalid"] == 2
    assert violations_by_constraint(vs) == {"H3": 2, "H5": 1}


def test_extract_json_finds_the_object_inside_prose():
    assert extract_json('here: {"a": 1} done') == {"a": 1}
    assert extract_json("no braces") is None


def test_a_partial_baseline_is_summarised_with_its_tiers_and_never_as_a_system():
    from breaking_test.baseline import BaselineResult, partial_summary
    from breaking_test.scoring import Verdict
    scored = [("T1", BaselineResult(Verdict("valid"), Verdict("valid"), 1, 10, 20)),
              ("T2", BaselineResult(Verdict("invalid", ["H3"]), Verdict("valid"), 2, 30, 40))]
    s = partial_summary(scored, "m", total=50)
    assert s["status"] == "partial" and s["model"] == "m"
    assert (s["requests_scored"], s["of"], s["tiers"]) == (2, 50, {"T1": 1, "T2": 1})
    assert s["single"]["valid"] == 1 and s["single"]["invalid"] == 1 and s["corrected"]["valid"] == 2
    assert "counts" not in s  # the comparison table and chart read "counts"; a partial run must never feed them
    assert partial_summary([], "m", total=50) is None


def test_no_key_means_the_baseline_is_not_run():
    assert config_from_env({"LLM_PROVIDER": "mock"}) is None
    assert config_from_env({"LLM_PROVIDER": "anthropic", "LLM_MODEL": "m", "LLM_API_KEY": ""}) is None
    cfg = config_from_env({"LLM_PROVIDER": "anthropic", "LLM_MODEL": "m", "LLM_API_KEY": "k"})
    assert cfg is not None and cfg.model == "m"
