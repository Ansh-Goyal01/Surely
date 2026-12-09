"""The Vercel api service deploys api/_src, a copy of the workspace packages. Fail if that copy has gone stale."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_vendored_copy_matches_the_workspace():
    r = subprocess.run([sys.executable, "scripts/build_vercel_api.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_vercel_config_routes_api_and_web():
    cfg = json.loads((ROOT / "vercel.json").read_text())
    assert set(cfg["services"]) == {"web", "api"}
    assert cfg["services"]["api"]["entrypoint"] == "index:app"
    assert (ROOT / "api" / "index.py").is_file() and (ROOT / "api" / "requirements.txt").is_file()
    assert [r["destination"]["service"] for r in cfg["rewrites"]] == ["api", "web"]
    reqs = (ROOT / "api" / "requirements.txt").read_text()
    for pkg in ("fastapi", "ortools", "reportlab", "httpx", "pydantic"):
        assert pkg in reqs
