# LeadPilot AI — System Architecture

## 1. Design Philosophy: Modular Monolith
LeadPilot AI uses a **modular monolith** architecture rather than microservices, Kafka, Kubernetes, or vector databases. For a small technology-services team handling inbound leads, a single FastAPI + LangGraph + SQLAlchemy backend paired with a React/Vite dashboard provides:
- Zero network overhead between workflow steps.
- Simple local setup and clear single-transaction consistency for deduplication and booking.
- Easy explainability in a 30-minute technical walkthrough.

## 2. Technology Choices & Rationale

| Layer | Choice | Why Selected |
|---|---|---|
| **Backend API** | FastAPI + Pydantic v2 | Strong runtime validation, automatic OpenAPI docs, clean dependency injection, high readability. |
| **Workflow Orchestration** | LangGraph (`StateGraph`) | Explicit typed state, conditional edges, easy tracing of all 19 nodes, bounded execution without uncontrolled agent loops. |
| **LLM SDK** | Official `google-genai` Python SDK | Direct structured JSON schema support (`response_schema`), token usage metadata, free-tier Flash model compatibility. |
| **Offline Dev Adapter** | `MockLLMProvider` | Lets CI, tests, and reviewers without a key run the entire pipeline safely—explicitly badged `OFFLINE SIMULATION`. |
| **ORM & Migrations** | SQLAlchemy 2.0 + Alembic | Single codebase supporting **SQLite** locally (zero setup) and **PostgreSQL (Supabase)** in hosted deployments via `DATABASE_URL`. |
| **Frontend** | React 19 + TypeScript (strict) + Vite + Tailwind CSS v4 | Fast, strongly typed, modern SaaS dashboard with clean modular components. |
| **Data Fetching & Forms** | TanStack Query + React Hook Form + Zod | Reliable cache invalidation, loading/error states, and schema-validated enquiry submission. |
| **Charts & Icons** | Recharts + Lucide React | Crisp operational visualizations and consistent accessible icons. |
| **Phone Parsing** | `phonenumbers` | Accurate E.164 normalization across Indian (`+91` / 10-digit) and international formats for cross-channel deduplication. |
| **Testing & Lint** | Pytest + pytest-cov + Ruff + TypeScript strict | Verifies business invariants, concurrency safety, guardrails, and build health. |

## 3. AI vs. Deterministic Code Boundary
| Responsibility | Handled By | Reason |
|---|---|---|
| Unstructured language understanding (English, Hinglish, Telugu-in-English, typos, rambling notes) | **LLM** (`prompts/v1`, `prompts/v2`) | Natural language variability is where LLMs excel. |
| Verbatim evidence quotes & clarifying question phrasing | **LLM** (validated by Pydantic) | Contextual phrasing grounded in the actual message. |
| Schema validation & repair retries | **Code** (Pydantic + bounded loop max 2) | Never trusts raw text blindly. |
| Event idempotency & cross-channel deduplication | **Code + DB Unique Constraints** | Race-safe and mathematically deterministic. |
| Opt-out, legal threats, complaints, prompt-injection detection | **Code (Regex Gate) + LLM Flags** | Defense in depth: prompt injection cannot disable safety checks. |
| Scoring (0–100), caps & Hot/Warm/Cold labels | **Code** (`scorer.py`) | Eliminates non-deterministic scores and blocks injection inflation. |
| Status transitions, rate limits & outbound dispatch checks | **Code** (`state_machine.py`, `rate_limits.py`) | Hard guarantees enforced right before execution. |
| Consultation slot availability & double-booking lock | **Code + DB Unique `active_slot_key`** | Prevents overlapping reservations reliably. |

## 4. Directory Map
- `backend/app/api/routes/` — FastAPI endpoints (`ingest.py`, `crm.py`, `system.py`).
- `backend/app/agents/` — `prompt_loader.py`, `cache.py`, `gemini_provider.py`, `mock_provider.py`, `qualifier.py`.
- `backend/app/workflows/` — `state_machine.py`, `graph.py` (19-node LangGraph).
- `backend/app/scoring/` — `scorer.py`, `confidence.py`.
- `backend/app/guardrails/` — `safety.py`, `rate_limits.py`.
- `backend/app/services/` — `normalization.py`, `identity.py`, `lead_pipeline.py`, `templates.py`, `audit.py`, `observability.py`, `settings_service.py`.
- `backend/app/integrations/` — `delivery.py`, `calendar.py` (simulated + optional Google Calendar interface).
- `backend/app/workers/` — `scheduler.py` (deterministic test-clock follow-up runner).
- `prompts/` — Versioned runtime prompts (`v1/`, `v2/`, `schemas/`, `repair.txt`, `templates/`).
- `evaluation/` — 60-scenario synthetic dataset, validator, resumable harness, JSON results, Markdown reports.
- `frontend/src/` — 10-page React TypeScript CRM & Evaluation dashboard.
