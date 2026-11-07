# Gateway API

> Status: Phase 0. Expanded in Phase 4 (REST + SSE).

| Method | Path | Description |
|---|---|---|
| GET | `/healthz` | gateway liveness: `{"status":"ok","service":"gateway"}` |
| GET | `/api/hello` | gateway status plus the solver's `/health`; `502` with an error body if the solver is unreachable |
