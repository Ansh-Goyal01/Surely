"""Minimal LLM client for the baseline: Anthropic Messages API or any OpenAI-compatible endpoint.

Configured only through the environment (.env): LLM_PROVIDER (anthropic | openai | local),
LLM_MODEL, LLM_API_KEY, LLM_BASE_URL. Without a key `config_from_env()` returns None and the
breaking test reports the baseline as NOT RUN: it never fabricates a baseline result.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1"
# Thinking models (Gemini 2.5+, Claude with thinking) spend this budget on hidden reasoning too; 8000 truncated
# Gemini Flash's JSON mid-itinerary, which would score the model on our limit rather than on its plan.
MAX_OUTPUT_TOKENS = 32000
TIMEOUT_S = 300
# Rate limits (429) and provider overloads (5xx) are transient: retry them with backoff so one blip does not
# abort a 50-request run. A retried call is the same call; it never changes how the reply is scored.
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRIES = 6
BACKOFF_S = 10.0


def post_with_retry(url: str, *, headers: dict[str, str], json: dict, sleep=time.sleep) -> httpx.Response:
    for attempt in range(MAX_RETRIES + 1):
        try:
            r = httpx.post(url, timeout=TIMEOUT_S, headers=headers, json=json)
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt == MAX_RETRIES:
                raise
            sleep(BACKOFF_S * 2 ** attempt)
            continue
        if r.status_code not in RETRY_STATUSES or attempt == MAX_RETRIES:
            r.raise_for_status()
            return r
        retry_after = r.headers.get("retry-after", "")
        sleep(float(retry_after) if retry_after.replace(".", "", 1).isdigit() else BACKOFF_S * 2 ** attempt)
    raise AssertionError("unreachable")


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str


@dataclass(frozen=True)
class LLMReply:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


def config_from_env(env: dict[str, str] | None = None) -> LLMConfig | None:
    env = dict(os.environ) if env is None else env
    provider = env.get("LLM_PROVIDER", "mock")
    model, key = env.get("LLM_MODEL", ""), env.get("LLM_API_KEY", "")
    if provider == "mock" or not model or (provider != "local" and not key):
        return None
    default_url = OPENAI_URL if provider == "openai" else ""
    return LLMConfig(provider, model, key, env.get("LLM_BASE_URL", default_url))


class LLM:
    def __init__(self, cfg: LLMConfig) -> None:
        self.cfg = cfg

    def complete(self, system: str, messages: list[dict[str, str]]) -> LLMReply:
        """Temperature 0. `messages` alternate user/assistant, starting and ending with user."""
        if self.cfg.provider == "anthropic":
            r = post_with_retry(ANTHROPIC_URL, headers={
                "x-api-key": self.cfg.api_key, "anthropic-version": "2023-06-01"},
                json={"model": self.cfg.model, "max_tokens": MAX_OUTPUT_TOKENS, "temperature": 0,
                      "system": system, "messages": messages})
            body = r.json()
            text = "".join(b.get("text", "") for b in body["content"] if b.get("type") == "text")
            usage = body.get("usage", {})
            return LLMReply(text, body.get("model") or self.cfg.model,
                            usage.get("input_tokens", 0), usage.get("output_tokens", 0))
        headers = {"Authorization": f"Bearer {self.cfg.api_key}"} if self.cfg.api_key else {}
        r = post_with_retry(f"{self.cfg.base_url.rstrip('/')}/chat/completions", headers=headers,
                            json={"model": self.cfg.model, "temperature": 0, "max_tokens": MAX_OUTPUT_TOKENS,
                                  "messages": [{"role": "system", "content": system}, *messages]})
        body = r.json()
        usage = body.get("usage", {})
        return LLMReply(body["choices"][0]["message"].get("content") or "", body.get("model") or self.cfg.model,
                        usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
