"""Minimal LLM client for the baseline: Anthropic Messages API or any OpenAI-compatible endpoint.

Configured only through the environment (.env): LLM_PROVIDER (anthropic | openai | local),
LLM_MODEL, LLM_API_KEY, LLM_BASE_URL. Without a key `config_from_env()` returns None and the
breaking test reports the baseline as NOT RUN: it never fabricates a baseline result.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1"
MAX_OUTPUT_TOKENS = 8000
TIMEOUT_S = 300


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
            r = httpx.post(ANTHROPIC_URL, timeout=TIMEOUT_S, headers={
                "x-api-key": self.cfg.api_key, "anthropic-version": "2023-06-01"},
                json={"model": self.cfg.model, "max_tokens": MAX_OUTPUT_TOKENS, "temperature": 0,
                      "system": system, "messages": messages})
            r.raise_for_status()
            body = r.json()
            text = "".join(b.get("text", "") for b in body["content"] if b.get("type") == "text")
            usage = body.get("usage", {})
            return LLMReply(text, self.cfg.model, usage.get("input_tokens", 0), usage.get("output_tokens", 0))
        headers = {"Authorization": f"Bearer {self.cfg.api_key}"} if self.cfg.api_key else {}
        r = httpx.post(f"{self.cfg.base_url.rstrip('/')}/chat/completions", timeout=TIMEOUT_S, headers=headers,
                       json={"model": self.cfg.model, "temperature": 0, "max_tokens": MAX_OUTPUT_TOKENS,
                             "messages": [{"role": "system", "content": system}, *messages]})
        r.raise_for_status()
        body = r.json()
        usage = body.get("usage", {})
        return LLMReply(body["choices"][0]["message"]["content"], self.cfg.model,
                        usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
