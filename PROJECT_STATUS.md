# LeadPilot AI — Final Project Status

**Candidate:** Sanapala Chakradhar  
**Assessment:** Prewise Digital — AI Engineer Intern (Agentic AI Lead Automation)  
**Last Updated:** 2026-12-29

## Status: Core Implementation, Offline Evaluation, Tests, Build & Documentation COMPLETE
*(Live Gemini evaluation, Chrome visual QA, Docker build, demo video recording, and GitHub push remain explicitly documented as external/user-controlled steps.)*

## Completed
- [x] Read official assignment PDF (`D:\Downloads\AI_Engineer_Assignment_Lead_Automation_Candidate.pdf`, 4 pages)
- [x] Initialized Git repository, `.gitignore` verified via `git check-ignore`, `.env.example`, `backend/.env.example`, and empty-key `backend/.env` placeholder (pasted key NOT written anywhere)
- [x] Backend modular monolith (`backend/app/`): FastAPI, Pydantic v2, SQLAlchemy 2.x (16 tables), Alembic initial migration (`4d8d1a93bf53`) verified on SQLite
- [x] Multi-source ingestion: Instagram webhook simulator (`POST /api/v1/webhooks/instagram`) & Website form (`POST /api/v1/leads/website`) + reply resume (`POST /api/v1/leads/{id}/reply`)
- [x] Event idempotency (`UNIQUE(source, external_event_id)`), cross-channel identity merging (`lead_identities`), conflict detection (`identity_conflict`), concurrent savepoint handling
- [x] Versioned prompt pack (`prompts/v1/`, `prompts/v2/`, `prompts/schemas/qualification_v1.json`, `prompts/repair.txt`, `prompts/templates/messages.json`) loaded dynamically at runtime with SHA-256 hashes
- [x] Official `google-genai` SDK adapter (`gemini_provider.py`) with free-tier pacing, SQLite disk cache, exponential backoff, bounded repair retries (max 2), and safe fallback + standalone `scripts/test_gemini_connection.py`
- [x] Deterministic offline `MockLLMProvider` clearly badged `OFFLINE SIMULATION`
- [x] 19-node explicit LangGraph workflow (`workflows/graph.py`) & code-enforced 15-state machine (`state_machine.py`)
- [x] Deterministic 100-point scorer (`scorer.py`) + heuristic confidence (`confidence.py`) with Hot-lead recall protection
- [x] Layered guardrails: deterministic safety regex gate, prompt-injection isolation, outbound template guardrail, rate limits (3/7d, 24h interval), permanent cross-channel opt-out suppression, PII/secret masking
- [x] Simulated delivery adapter, simulated consultation calendar (double-booking lock via `active_slot_key`), optional config-gated Google Calendar adapter stub, deterministic test-clock scheduler, error queue with idempotent retry, human review + feedback loop
- [x] 60-scenario synthetic evaluation dataset (`evaluation/datasets/leads_v1.json`, 23 `dev` / 37 `held_out`), validator, and resumable evaluation harness (`evaluation/scripts/run_eval.py`)
- [x] Actual measured offline evaluation completed across 3 iterations:
  - Final V1 (`mock`): acc `97.7%`, hot recall `100.0%`, macro F1 `97.8%`, ext `97.4%`, route `87.0%`, safety `100.0%`, dup `100.0%`
  - Final V2 (`mock`): acc `97.7%`, hot recall `100.0%`, macro F1 `97.8%`, ext `97.4%`, route `100.0%`, safety `100.0%`, dup `100.0%` (1 documented edge case: `AMB_007`)
- [x] React 19 + TypeScript (strict) + Vite + Tailwind CSS v4 dashboard (10 working routes) built cleanly (`dist/` produced, 0 TS errors)
- [x] 30/30 pytest unit & integration tests passing (79% total coverage; 90–100% on core models/schemas/graph/rate limits/masking/confidence)
- [x] Live local servers verified via HTTP smoke tests (`:8000` FastAPI + `:5173` Vite proxy, demo seeding, replay idempotency, cross-channel merge, `LP-SIM-8CB5E6` booking confirmation, CSV export, zero secrets in `/settings`)
- [x] Ruff lint clean (0 errors after auto-fix)
- [x] All 8 official deliverables + `ARCHITECTURE.md`, `SECURITY.md`, `API_REFERENCE.md`, `DEPLOYMENT.md`, `AI_USAGE.md`, `INTERVIEW_PREPARATION.md`, `REQUIREMENTS_MATRIX.md`
- [x] `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, `.github/workflows/ci.yml`

## Remaining External / Candidate-Controlled Items
- Paste Gemini API key into `backend/.env` (rotate any key previously shared in chat), run `scripts/test_gemini_connection.py`, set `GEMINI_MODEL`, and run `evaluation/scripts/run_eval.py --provider gemini --prompts v1,v2 --resume`.
- Visual browser walkthrough in Chrome requires Chrome remote debugging (`chrome://inspect/#remote-debugging`); API & Vite serving were verified directly over HTTP.
- Docker CLI not installed locally (Dockerfiles reviewed statically only).
- Record 3–5 min narrated demo video using `docs/DEMO_SCRIPT.md`.
- Complete candidate review checklist in `docs/AI_USAGE.md`, push to GitHub, optionally deploy, and submit official Microsoft Form with explicit authorization.
