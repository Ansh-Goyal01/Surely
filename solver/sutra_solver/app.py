"""FastAPI entry point. Run: uv run --package sutra-solver uvicorn sutra_solver.app:app --port 8001"""

import ortools
from fastapi import FastAPI

from sutra_solver.smoke import run_smoke_solve

app = FastAPI(title="SUTRA solver")


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "solver",
        "ortools": ortools.__version__,
        "cpsat_smoke": run_smoke_solve(),
    }
