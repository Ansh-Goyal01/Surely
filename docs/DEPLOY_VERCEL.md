# Deploy Surely on Vercel

One Vercel project serves the whole product at one URL: the React app, and the planner, Trip Watch, the mock TBO
platform and the booking layer as one Python function. No Docker, no database, no API key.

```
vercel.json ─┬─ service "web"  web/            Vite build, every path falls back to index.html
             └─ service "api"  api/index.py    FastAPI: surely_hosted.app (solver + Trip Watch + mock TBO + bookings)
   /api/*  → api        everything else → web
```

The web app is the same build as local development: it calls `/api/...` on its own origin, which Vercel routes to
the `api` service with the path unchanged.

## Deploy (about 5 minutes)

1. Push the repo to GitHub (it already holds `vercel.json`, `api/` and the vendored `api/_src`).
2. On [vercel.com/new](https://vercel.com/new), import the repo. Leave **Root Directory** as the repo root and the
   framework preset as detected: `vercel.json` defines both services, so there is nothing else to set.
3. Optional environment variables (Project → Settings → Environment Variables):

   | Variable | What it does | Default |
   |---|---|---|
   | `APPROVAL_SECRET` | Signs the one-use approval tokens. Set any long random string | a random secret per instance |
   | `LLM_API_KEY` | Gemini key (OpenAI-compatible endpoint) for the agent and the request parser | offline rule parser |
   | `LLM_MODEL`, `LLM_BASE_URL` | Override the Gemini model or endpoint | `gemini-flash-latest` |
   | `GROQ_API_KEY` | Backup provider if Gemini fails | none |
   | `SURELY_TODAY` | The demo's "today" for the planner | `2027-05-20` |

4. Deploy. Open `https://<project>.vercel.app/` for the story, `/planner`, `/how-it-works`, `/explore`, `/watch`.
   `https://<project>.vercel.app/api/ws/watch/health` should answer `{"watch":"ok","tbo":"ok",...}`.

With the CLI instead: `npm i -g vercel`, then `vercel` from the repo root for a preview and `vercel --prod` for
production.

## Keeping `api/_src` in step

Vercel builds each service from its own folder, so the `api` service carries a copy of the workspace packages in
`api/_src`. After changing anything in `models/`, `inventory/`, `solver/`, `tbosim/`, `hosted/`, `facts/` or
`eval/reports/`, refresh it before pushing:

```bash
uv run python scripts/build_vercel_api.py
```

`hosted/tests/test_vercel_bundle.py` fails if the copy is stale, so `uv run pytest` catches a forgotten refresh.

## What is different from running locally

- **State lives in the function instance.** Bookings, approvals, Trip Watch and the mock TBO platform keep their
  state in memory and in SQLite under `/tmp`. An instance that goes cold starts again from an empty book: press
  **Book the demo trip** on Live trips. Two visitors at the same moment can land on different instances.
- **The first request after idle is slow** (a cold start loads OR-Tools; a few seconds). Live trips shows a
  "Connecting" state with a timer and, if the backend can't be reached, which part failed and a Try again button.
- **Fast-forwarding six months** with the agency's book is the heaviest call (tens of seconds). It runs within the
  default function duration on current Vercel plans.
- **The MCP server and the Go gateway are not hosted.** They run locally (see the README). The hosted app is a
  Python port of the gateway's booking layer with the same routes, approval rules and saga behaviour.

The bundle is about 240 MB installed (OR-Tools and its numpy and pandas dependencies), under Vercel's 500 MB limit
for Python functions.

## Run the hosted app locally

The same app runs on one port in place of the Go gateway and the separate solver and mock TBO processes. On
Windows, `scripts\hosted.ps1` starts it with the web app and opens Live trips. Anywhere else:

```bash
uv sync --all-packages
uv run --package surely-hosted uvicorn surely_hosted.app:app --port 8080
cd web && npm run dev      # http://127.0.0.1:5173, proxies /api to :8080
```
