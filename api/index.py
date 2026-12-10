"""Vercel entrypoint for the `api` service (see vercel.json). The packages live in api/_src, copied there by
scripts/build_vercel_api.py, so this folder deploys on its own."""

import os
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "_src"
sys.path.insert(0, str(_SRC))
os.environ.setdefault("SURELY_FACTS", str(_SRC / "facts"))
os.environ.setdefault("REPORTS_DIR", str(_SRC / "reports"))

from surely_hosted.app import app  # noqa: E402

__all__ = ["app"]
