"""The optional language model for the hosted demo (a port of gateway/internal/agent).

A model only reads the message: it proposes an Intent, the solver validates it, and the solver does the planning.
With no key, or when every provider fails or is rate limited, the solver's own parser reads the message instead and
the reply says so. Providers are OpenAI-compatible endpoints: Gemini (LLM_API_KEY), then Groq (GROQ_API_KEY)."""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Callable

import httpx

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ = "https://api.groq.com/openai/v1"


class Agent:
    def __init__(self, solver_post: Callable[[str, dict], dict], env: dict[str, str] | None = None, timeout_s: float = 14.0) -> None:
        env = env if env is not None else dict(os.environ)
        self.post = solver_post
        self.timeout = timeout_s
        self.providers: list[dict[str, str]] = []
        if env.get("LLM_PROVIDER", "") != "mock":
            if env.get("LLM_API_KEY"):
                base = env.get("LLM_BASE_URL") or GEMINI
                self.providers.append({"name": "gemini" if "generativelanguage" in base else env.get("LLM_PROVIDER", "openai"),
                                       "model": env.get("LLM_MODEL") or "gemini-flash-latest", "key": env["LLM_API_KEY"], "base": base})
            if env.get("GROQ_API_KEY"):
                self.providers.append({"name": "groq", "model": env.get("GROQ_MODEL") or "openai/gpt-oss-120b",
                                       "key": env["GROQ_API_KEY"], "base": env.get("GROQ_BASE_URL") or GROQ})
        self.paused: dict[str, tuple[float, str]] = {}
        self.lock = threading.Lock()

    @property
    def live(self) -> bool:
        return bool(self.providers)

    def statuses(self) -> list[dict]:
        now = time.time()
        out = []
        for p in self.providers:
            until, why = self.paused.get(p["name"], (0.0, ""))
            out.append({"name": p["name"], "model": p["model"], "state": "paused" if until > now else "ready"} | ({"reason": why} if until > now else {}))
        return out

    def _pause(self, name: str, err: str) -> str:
        quota = "429" in err or "quota" in err.lower()
        why = "rate limit or daily quota reached" if quota else ("too slow" if "timeout" in err.lower() else err[:90])
        with self.lock:
            self.paused[name] = (time.time() + (900 if quota else 120), why)
        return why

    def _complete(self, p: dict, system: str, user: str) -> str:
        r = httpx.post(p["base"].rstrip("/") + "/chat/completions", timeout=self.timeout,
                       headers={"Authorization": f"Bearer {p['key']}"},
                       json={"model": p["model"], "temperature": 0,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        if r.status_code >= 400:
            raise RuntimeError(f"{r.status_code} {r.text[:120]}")
        return r.json()["choices"][0]["message"]["content"]

    def intent(self, message: str, brief: Any, has_trip: bool, cities: list[str]) -> tuple[dict | None, dict]:
        if not self.live:
            return None, {"source": "rules", "fallback": "offline mode: no language model is configured"}
        try:
            prompt = self.post("/ws/intent/prompt", {"message": message, "brief": brief, "has_trip": has_trip, "trip_cities": cities})
        except Exception:  # noqa: BLE001
            return None, {"source": "rules", "fallback": "could not prepare the request for the language model"}
        last = "no language model is available right now"
        for p in self.providers:
            until, why = self.paused.get(p["name"], (0.0, ""))
            if until > time.time():
                last = f"{p['name']} is paused ({why})"
                continue
            user = prompt["user"]
            for _ in range(2):
                try:
                    out = self._complete(p, prompt["system"], user)
                except Exception as exc:  # noqa: BLE001
                    last = f"{p['name']}: {self._pause(p['name'], str(exc))}"
                    break
                start, end = out.find("{"), out.rfind("}")
                try:
                    obj = json.loads(out[start:end + 1]) if start >= 0 and end > start else None
                except ValueError:
                    obj = None
                if isinstance(obj, dict):
                    obj["text"] = message
                    verdict = self.post("/ws/intent/validate", obj)
                    if verdict.get("valid"):
                        return verdict["intent"], {"source": "llm", "provider": p["name"], "model": p["model"]}
                user = prompt["user"] + "\n\nYour previous reply was invalid. Reply with ONE JSON object only."
            else:
                last = f"{p['name']}: the reply was not a valid Intent"
        return None, {"source": "rules", "fallback": last}
