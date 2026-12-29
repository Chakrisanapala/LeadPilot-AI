# LeadPilot AI — Deployment Guide

## 1. Suggested Hosted Architecture (Free/Low-Cost Friendly Options)
- **Frontend:** Vercel (or Netlify) — builds static Vite bundle from `frontend/dist`.
- **Backend:** Render / Railway / Fly.io (Python 3.12 container or web service running Alembic + Uvicorn).
- **Database:** Supabase PostgreSQL (connected via SQLAlchemy `postgresql+psycopg://...`).

> **Note:** Cloud hosting tiers, sleep policies, and quotas change frequently—do not assume unlimited free hosting. LeadPilot AI always runs completely locally with SQLite if cloud hosting is unavailable.

## 2. Database Setup (Supabase PostgreSQL)
1. Create a Supabase project and obtain the PostgreSQL connection string (`Session pooler` or direct URI).
2. Convert the scheme for SQLAlchemy + psycopg v3:
   ```text
   DATABASE_URL=postgresql+psycopg://postgres:<password>@<host>:5432/postgres?sslmode=require
   ```
3. Run Alembic migrations against the Supabase database:
   ```bash
   cd backend
   alembic upgrade head
   ```
   *(All 16 tables, indexes, foreign keys, and unique constraints match local SQLite identically.)*

## 3. Backend Deployment (Render / Docker)
- Build context: repository root; Dockerfile: `backend/Dockerfile`.
- Start command (if non-Docker Python service):
  ```bash
  cd backend && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- Health check path: `/api/v1/health`.
- **Required Production Environment Variables:**
  - `APP_ENV=production`
  - `DATABASE_URL=<supabase-postgresql-uri>`
  - `ADMIN_API_KEY=<strong-random-secret>` *(REQUIRED in production; blocks unrestricted review/retry/settings mutations)*
  - `CORS_ORIGINS=https://<your-frontend-domain>`
  - `LLM_PROVIDER=gemini` (or `mock` for zero-cost demo mode)
  - `GEMINI_API_KEY=<your-google-ai-studio-key>` *(only if running live Gemini)*
  - `GEMINI_MODEL=<verified-flash-model>` *(confirm with `scripts/test_gemini_connection.py`)*
  - `ALLOW_LIVE_EVAL_ENDPOINT=false`
  - `DEMO_MODE=true`
  - `DELIVERY_ADAPTER=simulated`
  - `CALENDAR_ADAPTER=simulated`

## 4. Frontend Deployment (Vercel)
1. Set Root Directory to `frontend`.
2. Build Command: `npm run build` | Output Directory: `dist`.
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://<your-backend-domain>/api/v1`
4. Add SPA fallback rewrite (`vercel.json` or dashboard rule) so deep links like `/leads/<id>` resolve to `/index.html`.
5. **Security check:** Never put `GEMINI_API_KEY` or `ADMIN_API_KEY` in any `VITE_*` variable!

## 5. Docker Compose (Local Container Run)
*(Note: Docker CLI was not installed on the local assessment workstation, so these files were reviewed statically rather than container-built locally.)*
```bash
docker compose up --build
```
- Backend: `http://127.0.0.1:8000`
- Frontend: `http://127.0.0.1:3000`

## 6. Troubleshooting
- **CORS errors:** Confirm `CORS_ORIGINS` matches the exact frontend origin (no trailing slash).
- **SQLite locked on Windows:** Ensure only one writer runs against `./data/leadpilot.db`; WAL mode and `busy_timeout=10000` are enabled automatically.
- **Gemini 429 quota error:** Free-tier Flash models cap RPM/RPD. Increase `LLM_MIN_INTERVAL_SECONDS` (e.g., `6.0`), keep `LLM_CACHE_ENABLED=true`, and use `--resume` on evaluations.
