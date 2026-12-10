"""Copy the Python packages the hosted app needs into api/_src, so the Vercel `api` service is self-contained.

Vercel builds each service from its own folder, so the workspace packages (models, inventory, solver, tbosim,
hosted) are copied in rather than referenced. Run this after changing any of them; `--check` fails if the copy is
stale, and hosted/tests/test_vercel_bundle.py runs that check with the rest of the tests.

    uv run python scripts/build_vercel_api.py          # refresh api/_src
    uv run python scripts/build_vercel_api.py --check  # exit 1 if api/_src is out of date
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "api" / "_src"

# source folder -> name inside api/_src
COPIES = {
    "models/surely_models": "surely_models",
    "inventory/surely_inventory": "surely_inventory",
    "inventory/fixtures": "fixtures",  # surely_inventory looks for ../fixtures next to itself
    "solver/surely_solver": "surely_solver",
    "solver/surely_checker": "surely_checker",
    "tbosim/surely_tbosim": "surely_tbosim",
    "hosted/surely_hosted": "surely_hosted",
    "facts": "facts",
    "eval/reports": "reports",
}
# breaking_test_runs is git-ignored local output (eval/reports keeps only the aggregate), so it never ships
SKIP_DIRS = {"__pycache__", "tests", ".pytest_cache", "breaking_test_runs"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def _digest(p: Path) -> str:
    # line endings are ignored, so a Windows checkout with autocrlf compares equal to the copy
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _files(src: Path):
    for p in sorted(src.rglob("*")):
        if p.is_file() and not (SKIP_DIRS & set(p.relative_to(src).parts)) and p.suffix not in SKIP_SUFFIXES:
            yield p


def manifest() -> dict[str, str]:
    """Every file the bundle should hold, mapped to the hash of its source."""
    out: dict[str, str] = {}
    for src, dst in COPIES.items():
        base = ROOT / src
        for p in _files(base):
            out[f"{dst}/{p.relative_to(base).as_posix()}"] = _digest(p)
    return out


def bundled() -> dict[str, str]:
    if not OUT.exists():
        return {}
    return {
        p.relative_to(OUT).as_posix(): _digest(p)
        for p in sorted(OUT.rglob("*"))
        if p.is_file() and not (SKIP_DIRS & set(p.relative_to(OUT).parts)) and p.suffix not in SKIP_SUFFIXES
    }


def build() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    n = 0
    for src, dst in COPIES.items():
        base = ROOT / src
        for p in _files(base):
            target = OUT / dst / p.relative_to(base)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)
            n += 1
    return n


def main() -> None:
    if "--check" in sys.argv:
        want, have = manifest(), bundled()
        stale = sorted(k for k in want.keys() | have.keys() if want.get(k) != have.get(k))
        if stale:
            print(f"api/_src is out of date ({len(stale)} files), e.g. {stale[:5]}")
            print("run: uv run python scripts/build_vercel_api.py")
            sys.exit(1)
        print(f"api/_src is up to date ({len(want)} files)")
        return
    print(f"copied {build()} files into {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
