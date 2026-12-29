# LeadPilot AI — Transparent AI Coding Assistant Disclosure

Per Prewise Digital's assignment rules (*"AI coding assistants are explicitly permitted... Disclose how you used them and be ready to explain every design decision"*), this document transparently discloses how AI assistance was used to build LeadPilot AI.

## Tools Used
- **Antigravity (AI Coding Assistant)** — used interactively during planning, implementation, testing, debugging, and documentation authoring inside the workspace `d:\Desktop\LeadPilot-AI`.

## Where AI Assistance Was Used
1. **Architecture & Planning:** Structuring the modular monolith layout (`backend/`, `frontend/`, `prompts/`, `evaluation/`, `docs/`), SQLAlchemy relational schema (16 tables), and LangGraph 19-node workflow.
2. **Code Generation Assistance:** Drafting FastAPI routes, Pydantic v2 schemas, Alembic migration setup, deterministic scorer/confidence modules, regex safety guardrails, `google-genai` SDK adapter with caching/pacing/repair loop, offline `MockLLMProvider`, evaluation harness script, and React + TypeScript + Tailwind UI components.
3. **Prompt Engineering Assistance:** Drafting versioned prompt templates (`prompts/v1/`, `prompts/v2/`, `prompts/repair.txt`, `prompts/templates/messages.json`).
4. **Testing & Debugging Assistance:** Authoring pytest unit/integration tests, discovering Windows SQLite `TemporaryDirectory` file-lock disposal issue, and diagnosing real routing/scoring bugs surfaced by the evaluation harness (missing-budget Hot booking, overly broad Warm clarification trigger, and exploratory Cold browsing routing to human review).
5. **Documentation Assistance:** Drafting initial versions of the README, Mini PRD, Scoring Rubric, Workflow Mermaid diagrams, Security doc, API reference, Demo Script, Reflection draft, and Interview Preparation guide.

## Known Limitations of AI-Generated Code
- AI-generated regexes and heuristics (in `parsing.py`, `safety.py`, `mock_provider.py`) handle common patterns well but cannot match human judgment or a well-prompted live LLM on subtle slang, sarcasm, or unseen adversarial phrasing.
- Static Dockerfiles and optional Google Calendar OAuth adapter were authored cleanly but not container-built or OAuth-verified in this workstation environment.
- Initial drafts required iterative fixes (e.g., `alembic.ini` missing `qualname`, JSX `->` syntax, Vite `ImportMeta.env` types, Windows SQLite disposal, and missing-budget scoring discipline).

## Automated Verification Performed
- Alembic autogenerate & upgrade verification on clean SQLite DB.
- Dataset validator (`evaluation/scripts/validate_dataset.py`) confirming 60 scenarios across all 7 categories.
- End-to-end offline evaluation harness (`evaluation/scripts/run_eval.py --provider mock --prompts v1,v2`).
- Pytest unit & integration suite with coverage reporting.
- Ruff backend linting.
- Frontend TypeScript strict check (`tsc --noEmit`) and production Vite build (`vite build`).
- Live running server smoke test & browser UI verification.

## Candidate Personal Review Checklist (Complete Before Submission!)
*(These items have **NOT** been claimed as completed until you personally perform them.)*
- [ ] Read and trace `backend/app/workflows/graph.py` from `ReceiveLead` to `RecordAuditEvent`.
- [ ] Read `backend/app/scoring/scorer.py` and `confidence.py`; be able to calculate a sample lead score by hand.
- [ ] Read `backend/app/services/identity.py` and explain event idempotency vs cross-channel deduplication vs identity conflict handling.
- [ ] Paste your own Gemini API key into `backend/.env` (consider rotating any key previously pasted in chat), run `scripts/test_gemini_connection.py`, and run live evaluation (`--provider gemini --prompts v1,v2 --resume`).
- [ ] Review `docs/EVALUATION_REPORT.md` and `docs/FAILURE_ANALYSIS.md` with your live Gemini results.
- [ ] Personalize `docs/REFLECTION.md` with your own observations and lessons learned.
- [ ] Record your 3–5 minute demo video using `docs/DEMO_SCRIPT.md`.
- [ ] Run `git status` and confirm `.env` and `backend/.env` are NOT staged or tracked before pushing to GitHub.
