"""The baseline client retries transient provider errors and nothing else."""

from __future__ import annotations

import httpx
import pytest

from breaking_test import llm


def _response(status: int, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, headers=headers or {}, json={"ok": status == 200},
                          request=httpx.Request("POST", "https://example.invalid/chat/completions"))


def _patch(monkeypatch: pytest.MonkeyPatch, statuses: list[tuple[int, dict[str, str]]]) -> list[int]:
    calls: list[int] = []

    def fake_post(url: str, **_: object) -> httpx.Response:
        status, headers = statuses[len(calls)]
        calls.append(status)
        return _response(status, headers)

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


def test_gives_up_after_the_retry_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [(429, {})] * (llm.MAX_RETRIES + 1))
    with pytest.raises(httpx.HTTPStatusError):
        llm.post_with_retry("u", headers={}, json={}, sleep=lambda _: None)
    assert len(calls) == llm.MAX_RETRIES + 1
