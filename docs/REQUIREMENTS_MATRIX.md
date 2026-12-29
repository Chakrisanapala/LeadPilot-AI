# LeadPilot AI — Final Requirements Matrix & Rubric Audit

Maps every requirement from Prewise Digital's official assignment (`AI_Engineer_Assignment_Lead_Automation_Candidate.pdf`) to actual implementation files, tests, and verified evidence.

Status values: `PASS`, `PARTIAL`, `FAIL`, `BLOCKED`, `NOT VERIFIED`. *(No invented assessment points awarded.)*

| # | Category | Official Requirement | Implementation Files | Evidence | Status |
|---|---|---|---|---|---|
| 1 | Functional (4.1) | Accept leads from >=2 sources (IG + website) & normalize | `api/routes/ingest.py`, `services/normalization.py`, `schemas/lead.py` | Unit tests + live HTTP smoke test (both sources) | PASS |
| 2 | Functional (4.1) | Schema-validated LLM output with retry & repair | `agents/qualifier.py`, `agents/gemini_provider.py`, `prompts/repair.txt` | `test_repair_fallback_timeout_and_delivery_failure` (repair + fallback verified with stubs; live Gemini untested without key) | PASS (mock/stub); NOT VERIFIED (live Gemini) |
| 3 | Functional (4.1) | Store full lead CRM record with history | `database/models.py`, `migrations/versions/4d8d1a93bf53_initial_schema.py` | Alembic upgrade + 16 tables + API tests | PASS |
| 4 | Functional (4.1) | Code-enforced lead status machine | `workflows/state_machine.py` | `test_state_machine_enforces_valid_transitions` + timeout fix verified | PASS |
| 5 | Functional (4.1) | Score Hot/Warm/Cold with reason, confidence, signals, rubric | `scoring/scorer.py`, `scoring/confidence.py`, `docs/SCORING_RUBRIC.md` | Unit tests + `sum(signals) == score` assertion | PASS |
| 6 | Functional (4.1) | Route by score (Hot booking, Warm follow-up, Cold park/nurture, Low-conf review) | `workflows/graph.py`, `integrations/calendar.py`, `services/lead_pipeline.py` | Integration tests + live `LP-SIM-8CB5E6` booking | PASS |
| 7 | Functional (4.1) | Handle missing info (clarifying Qs + conservative timeout scoring) | `workflows/graph.py`, `workers/scheduler.py` | `test_clarification_reply_rescore...` & `test_clarification_timeout_via_test_clock` | PASS |
| 8 | Reliability (4.2) | Cross-channel deduplication | `services/identity.py`, `database/models.py` (`lead_identities`) | Integration test + live merge test + `DUP_002`–`DUP_006` | PASS |
| 9 | Reliability (4.2) | Event idempotency | `services/lead_pipeline.py` (`UNIQUE(source, external_event_id)`) | Replay + 4-thread concurrency test + live replay | PASS |
| 10 | Reliability (4.2) | Failure handling (timeouts, malformed JSON, delivery/DB failures, error queue) | `services/audit.py`, `api/routes/system.py`, `workflows/graph.py` | Failure-injection tests + Error Queue API | PASS |
| 11 | Reliability (4.2) | Rate limits & opt-out enforcement | `guardrails/rate_limits.py`, `workflows/graph.py` | `test_opt_out_cancels_scheduled_followup_and_rate_limits` | PASS |
| 12 | Reliability (4.2) | Audit log (input, output, decision, action, model, prompt version) | `audit_logs` table, `services/audit.py`, `LogsPage.tsx` | Live `/logs` returned masked traces | PASS |
| 13 | Guardrails (4.3) | Prompt-injection resistance | `guardrails/safety.py`, `prompts/v2/`, `scoring/scorer.py` | Unit tests + `ADV_001/004/008` (100% resistance offline) | PASS |
| 14 | Guardrails (4.3) | No invented facts/prices/commitments/links | `prompts/templates/messages.json`, `guardrails/safety.py` | `test_safety_guardrails_and_outbound_validation` | PASS |
| 15 | Guardrails (4.3) | PII masking, opt-out, synthetic data only | `utils/masking.py`, `core/logging.py` | `test_pii_and_secret_masking` + synthetic datasets | PASS |
| 16 | Guardrails (4.3) | Sensitive cases immediately to human | `guardrails/safety.py`, `workflows/graph.py` | `ADV_002/005/006/007` (100% escalated) | PASS |
| 17 | Guardrails (4.3) | No secrets in code; `.env` gitignored | `.gitignore`, `.env.example`, `core/config.py` | `git check-ignore` + `/settings` check + repo secret scan | PASS |
| 18 | Evaluation (5) | >=30 labelled synthetic leads (60 built) | `evaluation/datasets/leads_v1.json` | `validate_dataset.py` PASSED (60 total, 23 dev / 37 held_out) | PASS |
| 19 | Evaluation (5) | Repeatable script, JSON + Markdown report, confusion matrix, Hot recall, extraction, routing, dedup, latency, cost | `evaluation/scripts/run_eval.py`, `evaluation/results/`, `evaluation/reports/` | Actual JSON & MD outputs generated | PASS (offline); BLOCKED (live Gemini cost/tokens pending API key) |
| 20 | Evaluation (5) | Compare >=2 prompt variants on same dataset | `prompts/v1/`, `prompts/v2/`, `comparison.json` | Offline comparison measured (V1 87.0% vs V2 100.0% routing); live LLM comparison pending key | PARTIAL (live LLM pending key) |
| 21 | Evaluation (5) | Honest failure analysis & before/after changes | `docs/FAILURE_ANALYSIS.md`, `evaluation/reports/failure_analysis.md` | 3 measured iterations documented + remaining `AMB_007` | PASS |
| 22 | Deliverables (6.1) | Code + README | `README.md` | Complete setup, commands, API examples, disclosures | PASS |
| 23 | Deliverables (6.2) | Workflow + DB ER Mermaid diagrams | `docs/WORKFLOW.md` | Complete Mermaid diagrams | PASS |
| 24 | Deliverables (6.3) | Versioned prompt pack | `prompts/README.md`, `v1/`, `v2/`, `schemas/`, `repair.txt`, `templates/` | Loaded directly at runtime with SHA-256 hash | PASS |
| 25 | Deliverables (6.4) | One-page scoring rubric | `docs/SCORING_RUBRIC.md` | Matches `scorer.py` & `confidence.py` | PASS |
| 26 | Deliverables (6.5) | Evaluation report | `docs/EVALUATION_REPORT.md` | Matches JSON outputs exactly | PASS |
| 27 | Deliverables (6.6) | Mini PRD (1–2 pages) | `docs/MINI_PRD.md` | Complete with targets vs measured | PASS |
| 28 | Deliverables (6.7) | Demo video prep (3–5 min) | `docs/DEMO_SCRIPT.md`, `sample_payloads/` | 4-min script ready; narrated video NOT yet recorded | PARTIAL (script ready; video recording pending) |
| 29 | Deliverables (6.8) | Reflection (half page) | `docs/REFLECTION.md` | Grounded draft flagged for candidate review | PASS |
| 30 | Policy (8) | Transparent AI disclosure | `docs/AI_USAGE.md` | Honest disclosure + personal review checklist | PASS |
| 31 | Bonus | Multilingual handling (English, Hinglish, Telugu) | `parsing.py`, `prompts/v2/`, `leads_v1.json` | Tested in unit tests + `NOISY_001/002/003/005/008` | PASS |
| 32 | Bonus | Observability traces (local viewer + optional Langfuse) | `services/observability.py`, `LogsPage.tsx` | Local masked trace viewer verified via `/logs` | PASS (local); NOT VERIFIED (Langfuse cloud) |
| 33 | Bonus | Operational 10-page dashboard + Simulator | `frontend/src/pages/` | TypeScript strict + `vite build` passed; Chrome visual QA blocked (remote debug off) | PARTIAL (build & API verified; visual browser QA blocked) |
| 34 | Bonus | Human feedback loop | `human_feedback` table, `/reviews/feedback-report` | `test_api_end_to_end_demo_review_csv_and_security` | PASS |
| 35 | Bonus | Optional Google Calendar adapter | `integrations/calendar.py` | Config-gated interface only (no OAuth creds) | NOT VERIFIED |
| 36 | Infra | Dockerfiles + docker-compose + CI | `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Static review only (Docker CLI absent locally) | PARTIAL (not container-built locally) |
