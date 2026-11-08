"""The baseline client retries transient provider errors and nothing else."""

from __future__ import annotations

import httpx
import pytest

from breaking_test import llm


def _response(status: int, headers: dict[str, str] | None = None, body: dict | None = None) -> httpx.Response:
    return httpx.Response(status, headers=headers or {}, json=body if body is not None else {"ok": status == 200},
                          request=httpx.Request("POST", "https://example.invalid/chat/completions"))


def _patch(monkeypatch: pytest.MonkeyPatch, statuses: list[tuple]) -> list[int]:
    calls: list[int] = []

    def fake_post(url: str, **_: object) -> httpx.Response:
        status, headers, *body = statuses[len(calls)]
        calls.append(status)
        return _response(status, headers, body[0] if body else None)

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    return calls


def test_retries_rate_limit_then_returns_the_success(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(429, {"retry-after": "3"}), (503, {}), (200, {})])
    slept: list[float] = []
    r = llm.post_with_retry("u", headers={}, json={}, sleep=slept.append)
    assert r.status_code == 200
    assert calls == [429, 503, 200]
    assert slept == [3.0, llm.BACKOFF_S * 2]  # honours Retry-After, then backs off exponentially


def test_does_not_retry_a_client_error(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(400, {})])
    with pytest.raises(httpx.HTTPStatusError):
        llm.post_with_retry("u", headers={}, json={}, sleep=lambda _: None)
    assert calls == [400]


def _google_429(quota_id: str, delay: str) -> dict:
    """The shape of Gemini's 429 body (OpenAI-compatible endpoint), trimmed to the fields that matter."""
    return {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]}}


def test_a_daily_quota_stops_the_run_instead_of_sleeping_for_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(429, {}, _google_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "62768s"))])
    slept: list[float] = []
    with pytest.raises(llm.QuotaExhausted) as exc:
        llm.post_with_retry("u", headers={}, json={}, sleep=slept.append)
    assert calls == [429] and slept == []
    assert exc.value.retry_after_s == 62768


def test_a_short_per_minute_limit_waits_the_delay_the_provider_asks_for(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(429, {}, _google_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "21s")),
                                 (200, {})])
    slept: list[float] = []
    assert llm.post_with_retry("u", headers={}, json={}, sleep=slept.append).status_code == 200
    assert calls == [429, 200] and slept == [21.0]


def test_a_retry_after_longer_than_the_wait_cap_is_treated_as_exhausted(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, [(429, {"retry-after": str(int(llm.MAX_WAIT_S) + 1)})])
    with pytest.raises(llm.QuotaExhausted):
        llm.post_with_retry("u", headers={}, json={}, sleep=lambda _: None)


def test_gives_up_after_the_retry_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(429, {})] * (llm.MAX_RETRIES + 1))
    with pytest.raises(httpx.HTTPStatusError):
        llm.post_with_retry("u", headers={}, json={}, sleep=lambda _: None)
    assert len(calls) == llm.MAX_RETRIES + 1
