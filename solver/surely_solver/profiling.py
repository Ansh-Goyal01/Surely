"""Wall-clock stage timings for one plan or repair request.

Behaviour-neutral: `stage()` only measures. Stages are recorded on the calling thread (work handed to a pool
thread is timed as the wall time the caller waits for it), so the stages of one request add up to at most its
total and never double-count concurrent work.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_current: ContextVar[dict[str, float] | None] = ContextVar("surely_stages", default=None)


@contextmanager
def recording(prefix: str | None = None) -> Iterator[dict[str, float]]:
    """Collect the stages timed inside this block. With `prefix`, they are also added to the enclosing
    recording as `<prefix>_<stage>` (e.g. the stages of an escalated re-solve)."""
    parent = _current.get()
    stages: dict[str, float] = {}
    token = _current.set(stages)
    try:
        yield stages
    finally:
        _current.reset(token)
        if prefix and parent is not None:
            for name, secs in stages.items():
                key = f"{prefix}_{name}"
                parent[key] = round(parent.get(key, 0.0) + secs, 4)


@contextmanager
def stage(name: str) -> Iterator[None]:
    stages = _current.get()
    started = time.perf_counter()
    try:
        yield
    finally:
        if stages is not None:
            stages[name] = round(stages.get(name, 0.0) + time.perf_counter() - started, 4)
