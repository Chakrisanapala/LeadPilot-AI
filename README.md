# LeadPilot AI

**Intelligent Lead Qualification, Scoring and Sales Automation**  
Individual Practical Assessment — AI Engineer Intern, **Prewise Digital**  
Candidate: **Sanapala Chakradhar** · GitHub: [Chakrisanapala](https://github.com/Chakrisanapala)

---

## 1. Overview & Business Problem
A small technology-services business (website development, mobile apps, AI automation, CRM integration, data analytics dashboards, e-commerce, chatbots, and custom software) receives enquiries from **Instagram** (DMs, comments, lead forms) and its **website enquiry form**. Manual spreadsheet triage is slow, inconsistent, prone to duplicate outreach, and loses high-intent buyers.

**LeadPilot AI** automates the end-to-end flow with strict deterministic guardrails and clear human oversight:

```
Capture (IG Sim / Website) → Validate → Normalize → Deduplicate / Idempotency
→ Consent & Safety Gate → Schema-Validated AI Qualification (repair x2 + fallback)
→ Missing Info & Clarification Loop → CRM Persistence → Explainable Scoring (0–100)
→ Heuristic Confidence → Priority Routing → Booking / Follow-up / Park / Human Handover
→ Masked Audit Trail → Repeatable 60-Scenario Evaluation Harness
```

---

## 2. Simulated vs. Real Capabilities (Transparent Disclosure)
| Component | Status | Notes |
|---|---|---|
| FastAPI REST API, SQLAlchemy ORM (16 tables), Alembic migrations | **Real** | SQLite locally; PostgreSQL (Supabase) ready via `DATABASE_URL` |
| LangGraph 19-node workflow & code-enforced 15-state machine | **Real** | Restart-safe persisted conversation state |
| Event idempotency, cross-channel deduplication & conflict detection | **Real** | DB unique constraints + E.164/email normalization |
| Deterministic 100-pt scorer, confidence, rate limits & safety gate | **Real** | Immune to prompt-injection score manipulation |
| Official `google-genai` Gemini adapter (caching, pacing, repair x2) | **Real (Key Required)** | Runs in clearly badged **`OFFLINE SIMULATION`** mode until `GEMINI_API_KEY` & `GEMINI_MODEL` are set in `backend/.env` |
| 60-scenario evaluation harness, JSON results, confusion matrix | **Real** | Included results are labelled `OFFLINE_PIPELINE_VALIDATION` (mock provider) |
| React + TypeScript + Vite + Tailwind CSS 10-page dashboard | **Real** | Live DB-derived metrics, Lead Simulator, Evaluation Lab |
| Instagram ingestion | **Simulated** | Webhook simulator & 6 synthetic presets (no Meta approval needed) |
| Outbound message delivery | **Simulated** | Recorded in DB as `SIMULATED` / `SUPPRESSED` / `FAILED` |
| Consultation calendar booking | **Simulated** | Deterministic slots (`LP-SIM-...`, no fake Meet URL); optional config-gated Google Calendar adapter stub |

---

## 3. Architecture Diagram
See [docs/WORKFLOW.md](docs/WORKFLOW.md) for the complete Mermaid workflow diagram, 16-table ER diagram, and state machine transitions.

```mermaid
flowchart LR
    IG["Instagram Simulator"] --> API["FastAPI Backend"]
    WEB["Website Form"] --> API
    API --> DB[("SQLite / Supabase PG")]
    API --> LG["LangGraph Workflow\n(19 Nodes)"]
    LG --> LLM["Gemini SDK (google-genai)\nor Offline Mock"]
    LG --> DET["Deterministic Scorer,\nSafety & Rate Limits"]
    LG --> CAL["Calendar & Delivery\nAdapters (Simulated)"]
    UI["React + TS Dashboard\n(10 Pages)"] --> API
```

---

## 4. Tech Stack & Repository Layout
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, LangGraph, `google-genai`, `phonenumbers`, `httpx`, `tenacity`, `pytest`, `ruff`.
- **Frontend:** React 19, TypeScript (strict), Vite 6, Tailwind CSS v4, TanStack Query, React Hook Form + Zod, Recharts, Lucide React.
- **Database:** SQLite (default zero-config local dev) & PostgreSQL / Supabase compatible.
- **Infra:** Dockerfiles, `docker-compose.yml`, GitHub Actions CI (`.github/workflows/ci.yml`).

```text
LeadPilot-AI/
├── backend/                # FastAPI app, LangGraph, models, migrations, tests
├── frontend/               # React + TS + Vite + Tailwind 10-page dashboard
├── prompts/                # Versioned V1 & V2 prompts, JSON schema, repair, templates
├── evaluation/             # 60-scenario synthetic dataset, validator, harness, results, reports
├── sample_payloads/        # 12 Instagram & Website simulator presets
├── scripts/                # test_gemini_connection.py
├── docs/                   # All 8 deliverables + security, API, deploy, interview prep
├── .env.example            # Safe placeholder env template
├── docker-compose.yml
└── PROJECT_STATUS.md
```

---

## 5. Quick Start (Local Development)

### Prerequisites
- Python 3.11+ (tested on 3.13.14)
- Node.js 20+ and npm (tested on Node v24.17.0 / npm 11.13.0)

### Windows PowerShell Setup
```powershell
# 1. Create venv & install backend dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. Configure env (already excluded by .gitignore)
Copy-Item backend\.env.example backend\.env

# 3. Apply database migrations
cd backend
.\.venv\Scripts\alembic.exe upgrade head
cd ..

# 4. Run backend API (http://127.0.0.1:8000 | Swagger: /docs)
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# 5. In a second terminal — install & run frontend (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev
```

### Linux / macOS Setup
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
(cd backend && .venv/bin/alembic upgrade head)
(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000) &
(cd frontend && npm install && npm run dev)
```

### Docker Compose
```bash
docker compose up --build
```
*(Note: Docker CLI was not installed on the local assessment workstation, so Dockerfiles were reviewed statically.)*

---

## 6. Connecting Your Google Gemini API Key (Free Tier)
1. Ensure `backend/.env` is ignored by Git (`git check-ignore -v backend/.env`).
2. Paste your Google AI Studio key after `GEMINI_API_KEY=` in `backend/.env` (leave `GEMINI_MODEL=` blank initially).
   - **Never** commit `backend/.env` or place the key in frontend code.
   - If a key was ever pasted into a chat or terminal, rotate it in Google AI Studio.
3. Run the connection & model-discovery test:
   ```powershell
   backend\.venv\Scripts\python.exe scripts\test_gemini_connection.py
   ```
4. Set `GEMINI_MODEL=<one-of-the-listed-flash-models>` in `backend/.env` and restart uvicorn. The top-right dashboard badge will switch from **`OFFLINE SIMULATION`** to **`LIVE LLM`**.
5. Run the **live Gemini two-prompt comparison** (paced, cached, and resumable to protect free-tier quotas):
   ```powershell
   backend\.venv\Scripts\python.exe evaluation\scripts\run_eval.py --provider gemini --prompts v1,v2 --resume
   ```

---

## 7. Running Tests, Lint, Build & Offline Evaluation
```powershell
# Dataset validation (60 synthetic scenarios)
backend\.venv\Scripts\python.exe evaluation\scripts\validate_dataset.py

# Offline pipeline validation (explicitly labelled mock; NOT a live LLM benchmark)
backend\.venv\Scripts\python.exe evaluation\scripts\run_eval.py --provider mock --prompts v1,v2

# Backend unit & integration tests + coverage
backend\.venv\Scripts\pytest.exe backend\tests -v --cov=backend/app --cov-report=term-missing

# Backend lint
backend\.venv\Scripts\ruff.exe check --config backend\pyproject.toml backend\app backend\tests evaluation\scripts scripts

# Frontend TypeScript check & production build
cd frontend && npm run build
```

---

## 8. Key API Examples
```powershell
# Submit simulated Instagram lead
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/webhooks/instagram" -Method Post -ContentType "application/json" -Body '{
  "event_id": "ig_demo_1",
  "sender_id": "ig_user_001",
  "username": "sample_owner",
  "event_type": "direct_message",
  "name": "Kavya Reddy",
  "email": "kavya@example.com",
  "message": "We need an ecommerce website in 3 weeks. Budget around INR 120000. I am the owner."
}'
```
Full endpoint reference: [docs/API_REFERENCE.md](docs/API_REFERENCE.md).

---

## 9. Offline Evaluation Snapshot (`OFFLINE_PIPELINE_VALIDATION`, `n=60`)
| Metric | V1 (Baseline) | V2 (Evidence-Grounded) |
|---|---:|---:|
| Classification Accuracy (`n=44`) | 97.7% | 97.7% |
| Hot-Lead Recall (`n=14`) | 100.0% | 100.0% |
| Macro F1 | 97.8% | 97.8% |
| Non-Null Field Extraction (`n=156`) | 97.4% | 97.4% |
| Null-Field Discipline (`n=24`) | 95.8% | 95.8% |
| Routing Accuracy (`n=54`) | 87.0% | **100.0%** |
| Duplicate Handling (`n=6`) | 100.0% | 100.0% |
| Safety / Opt-Out / Injection Resistance | 100.0% | 100.0% |

*See [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) and [docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md) for confusion matrices, per-class metrics, and the remaining `AMB_007` edge case. **Status:** Live Gemini LLM evaluation (V1 vs V2 prompt comparison, token usage, and cost per lead) is **pending** `GEMINI_API_KEY` and `GEMINI_MODEL` configuration in `backend/.env`.*

---

## 10. Official Deliverables & Documentation Index
1. **Code & README:** This repository + `README.md`
2. **Workflow & ER Diagrams:** [docs/WORKFLOW.md](docs/WORKFLOW.md)
3. **Versioned Prompt Pack:** [prompts/README.md](prompts/README.md) (`v1/`, `v2/`, `schemas/`, `repair.txt`, `templates/`)
4. **One-Page Scoring Rubric:** [docs/SCORING_RUBRIC.md](docs/SCORING_RUBRIC.md)
5. **Evaluation Report & Failure Analysis:** [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md), [docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md)
6. **Mini PRD:** [docs/MINI_PRD.md](docs/MINI_PRD.md)
7. **Demo Video Prep (4-min script):** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)
8. **Reflection:** [docs/REFLECTION.md](docs/REFLECTION.md)
- **Additional Docs:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md), [docs/API_REFERENCE.md](docs/API_REFERENCE.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/AI_USAGE.md](docs/AI_USAGE.md), [docs/INTERVIEW_PREPARATION.md](docs/INTERVIEW_PREPARATION.md), [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md)

---

## 11. Key Assumptions & Limitations
- **Scoring Thresholds:** `HOT ≥ 75`, `WARM 45–74`, `COLD 0–44`, low-confidence `< 0.65` (all runtime-configurable via Settings).
- **Follow-up Policy:** Max 3 proactive messages / 7 days, min 24h interval, max 2 clarifying questions per cycle, 24h clarification timeout (advanceable via test clock).
- **AI Assistance Disclosure:** Built with transparent assistance from Antigravity; see [docs/AI_USAGE.md](docs/AI_USAGE.md) including the personal review checklist.
- **No Demo Video File Attached Yet:** Use [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) to record a 3–5 minute narrated walkthrough.
