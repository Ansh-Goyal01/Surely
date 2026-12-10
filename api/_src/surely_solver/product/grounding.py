"""Grounding guard (spec section 4, rule 4): prose may only contain numbers and proper nouns present in its inputs.

`ungrounded(text, *sources)` returns what in `text` is NOT in the sources. The deterministic replies in this package
pass it by construction (the tests prove it); any language-model rephrasing must pass it too, or the gateway discards the
rephrase and shows the deterministic text.
"""

from __future__ import annotations

import json
import re
from typing import Any

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
WORD = re.compile(r"[A-Za-zÀ-ÿ'’][A-Za-zÀ-ÿ'’-]*")
CONNECTORS = {"i", "a", "an", "the", "it", "if", "in", "on", "at", "to", "of", "and", "or", "but", "so", "as", "is", "are",
              "we", "you", "your", "this", "that", "here", "there", "what", "when", "where", "how", "why", "do", "does",
              "yes", "no", "not", "surely", "ok", "okay", "hello", "hi", "got", "tell", "say", "try", "see", "all", "each",
              "day", "days", "night", "nights", "from", "for", "with", "per", "apply", "noted", "opened", "kept", "added",
              "removed", "changed", "usually", "only", "any", "some", "my", "me", "our", "us", "go", "let", "please"}


def _flatten(source: Any) -> str:
    if isinstance(source, str):
        return source
    return json.dumps(source, ensure_ascii=False, default=str)


def _digits(s: str) -> str:
    return s.replace(",", "").rstrip(".")


def ungrounded(text: str, *sources: Any) -> list[str]:
    """Numbers and capitalised words (not at a sentence start) in `text` that no source contains."""
    haystack = "\n".join(_flatten(s) for s in sources)
    low = haystack.lower()
    bare = {_digits(n) for n in NUMBER.findall(haystack)}
    missing: list[str] = []
    for n in NUMBER.findall(text):
        if _digits(n) not in bare and _digits(n) not in low.replace(",", ""):
            missing.append(n)
    for sentence in re.split(r"(?<=[.!?:])\s+|\n", text):
        words = WORD.findall(sentence)
        for i, w in enumerate(words):
            if i == 0 or not w[0].isupper() or w.lower() in CONNECTORS:
                continue
            if w.lower().strip("'’") not in low:
                missing.append(w)
    return missing


def is_grounded(text: str, *sources: Any) -> bool:
    return not ungrounded(text, *sources)
