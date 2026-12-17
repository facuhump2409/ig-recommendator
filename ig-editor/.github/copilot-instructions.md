# Copilot Instructions — IG Editor

## Architecture

Full-stack app for analyzing Instagram photos using AI vision. Two independent codebases in one repo:

- **`backend/`** — Python (FastAPI + Uvicorn), runs in Docker on `127.0.0.1:8001`. Scrapes IG profile photos via Instaloader and calls the OpenClaw gateway's OpenAI-compatible API through the dedicated `openclaw/ig-editor` agent. `pipeline.py` runs parallel feed analysis and streams NDJSON progress. `vibe.py` holds the saved target-vibe settings and fixed ranking rubric. `analyzer.py` handles feed-profile snapshots and stories. Serves the built frontend from `static/dist/`.
- **`frontend/`** — React 18 + Vite + Tailwind CSS. Builds into `backend/static/dist/`. Two pages: Feed (shows cached profile grid) and Analyze (upload photos for AI recommendations). No router library — tab state managed in `App.jsx`.

Data flow: Frontend → FastAPI endpoints (`/scrape`, `/profile-cache`, `/feed-profile`, `/vibe`, `/analyze`, `/analyze-stories`, `/analyses`) → Instaloader / OpenClaw vision API.

## Build & Run

```bash
# Full stack (production) — from repo root
docker compose up --build

# Frontend dev (with hot reload, proxies API to backend)
cd frontend && npm run dev

# Build frontend into backend static dir
cd frontend && npm run build

# Backend dev (outside Docker)
cd backend && uvicorn main:app --host 0.0.0.0 --port 8001 --reload

# Backend tests (OpenClaw is stubbed)
cd backend && pip install -r requirements.txt -r requirements-dev.txt && python -m pytest -q
```

No linter is configured.

## Key Conventions

- The app UI is in **Spanish** (Argentine Spanish). Keep all user-facing text in Spanish.
- Feed prompts in `pipeline.py` return a strict JSON schema with rubric sub-scores (`vibe_fit`, `feed_cohesion`, `quality`), evidence, and editing parameters (-100 to +100). The backend validates those fields and computes `score`, `rank`, and `include` with `vibe.rank_recommendations`. Coordinate schema changes with `frontend/src/components/RecommendationCard.jsx` and keep saved History results readable.
- Feed analysis requires a saved vibe and a valid feed snapshot. Never save a result whose `complete` field is `false`.
- The gateway accepts at most 8 images per request.
- Vite proxies API routes to `localhost:8001` during dev. Add new routes to the `vite.config.js` proxy and to `api_prefixes` in `main.py`.
- Frontend builds output to `../backend/static/dist/` (relative to `frontend/`). The backend serves this as SPA with a catch-all route.
- Instaloader session is loaded from `~/.config/instaloader/session-facuhump` (mounted into Docker via docker-compose volume).
