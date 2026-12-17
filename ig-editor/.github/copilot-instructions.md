# Copilot Instructions — IG Editor

## Architecture

Full-stack app for analyzing Instagram photos using AI vision. Two independent codebases in one repo:

- **`backend/`** — Python (FastAPI + Uvicorn), runs in Docker on port 8001. Scrapes IG profile photos via Instaloader, serves a vision-based analysis endpoint that calls an OpenAI-compatible API (`openclaw`) to evaluate new photos against the existing feed aesthetic. Serves the built frontend as static files from `static/dist/`.
- **`frontend/`** — React 18 + Vite + Tailwind CSS. Builds into `backend/static/dist/`. Two pages: Feed (shows cached profile grid) and Analyze (upload photos for AI recommendations). No router library — tab state managed in `App.jsx`.

Data flow: Frontend → FastAPI endpoints (`/scrape`, `/profile-cache`, `/analyze`) → Instaloader / OpenClaw vision API.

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
```

No test suite or linter is configured.

## Key Conventions

- The app UI is in **Spanish** (Argentine Spanish). Keep all user-facing text in Spanish.
- The AI analysis prompt in `analyzer.py` returns a strict JSON schema with photo editing parameters (brightness, contrast, saturation, etc. on a -100 to +100 scale). Changes to this schema must be coordinated between `analyzer.py` (prompt) and `frontend/src/components/RecommendationCard.jsx` (display).
- Vite proxies `/scrape`, `/analyze`, and `/profile-cache` to `localhost:8001` during dev — add new API routes to `vite.config.js` proxy config too.
- Frontend builds output to `../backend/static/dist/` (relative to `frontend/`). The backend serves this as SPA with a catch-all route.
- Instaloader session is loaded from `~/.config/instaloader/session-facuhump` (mounted into Docker via docker-compose volume).
