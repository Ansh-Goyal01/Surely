"""A tiny write-through JSON store on SQLite, so watched trips survive a restart (same design as the mock TBO store).

One table, (namespace, key) -> JSON. Good enough for a single-node demo and for one small server
in production-like runs; swapping in Postgres means re-implementing these five methods.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


class Store:
    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS kv (ns TEXT, k TEXT, v TEXT, PRIMARY KEY (ns, k))")
        self._db.commit()
        self._lock = threading.Lock()

    def put(self, ns: str, key: str, value: Any) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?, ?)", (ns, key, json.dumps(value, default=str)))
            self._db.commit()

    def get(self, ns: str, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._db.execute("SELECT v FROM kv WHERE ns = ? AND k = ?", (ns, key)).fetchone()
        return json.loads(row[0]) if row else default

    def all(self, ns: str) -> list[Any]:
        with self._lock:
            rows = self._db.execute("SELECT v FROM kv WHERE ns = ? ORDER BY rowid", (ns,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def delete(self, ns: str, key: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM kv WHERE ns = ? AND k = ?", (ns, key))
            self._db.commit()

    def clear(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM kv")
            self._db.commit()
