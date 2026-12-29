# LeadPilot AI — 30-Minute Technical Walkthrough & Interview Preparation

**Candidate:** Sanapala Chakradhar  
**Format:** 30-minute walkthrough following the 48-hour take-home submission.

---

## Suggested 30-Minute Walkthrough Agenda
| Time | Topic | Files to Open |
|---|---|---|
| 00–03 min | Business context, modular monolith, AI vs code boundary | `README.md`, `docs/ARCHITECTURE.md` |
| 03–08 min | Live walkthrough of 1 Hot lead → reply → booking + 1 injection | Browser Simulator + Conversations + Meetings |
| 08–14 min | Deep dive: LangGraph workflow, state machine, repair retries | `backend/app/workflows/graph.py`, `state_machine.py`, `agents/qualifier.py` |
| 14–19 min | Deep dive: Dedup, idempotency, booking lock, opt-out & rate limits | `services/identity.py`, `database/models.py`, `guardrails/rate_limits.py` |
| 19–25 min | Evaluation rigor: 60-case dataset, confusion matrix, V1 vs V2, failures | `evaluation/scripts/run_eval.py`, `docs/EVALUATION_REPORT.md`, `FAILURE_ANALYSIS.md` |
| 25–30 min | Trade-offs, production roadmap, AI usage disclosure & Q&A | `docs/REFLECTION.md`, `docs/AI_USAGE.md` |

---

## One Complete Lead Lifecycle (Concrete Trace)
1. `POST /api/v1/webhooks/instagram` (`backend/app/api/routes/ingest.py`) receives `InstagramWebhookPayload`.
2. `ingest_instagram_lead()` (`services/lead_pipeline.py`) calls `normalize_instagram_payload()` (`services/normalization.py`) → produces `NormalizedLeadInput` with normalized email/phone and SHA-256 `payload_hash`.
3. `_register_inbound_event()` inserts into `inbound_events` protected by `UNIQUE(source, external_event_id)`. Replays stop immediately and return `idempotent_replay=True`.
4. `compile_lead_workflow(...).invoke(init_state)` runs the LangGraph nodes in `workflows/graph.py`:
   - `resolve_identity` → matches/merges `lead_identities` or creates `leads` row.
   - `check_consent` → persists inbound `messages` row and reads consent/opt-out flag.
   - `detect_sensitive_content` → deterministic regex gate (`guardrails/safety.py`).
   - `extract_qualification` → `LeadQualifier.qualify()` calls `GeminiLLMProvider` (or `MockLLMProvider`) using `prompts/v2/`.
   - `validate_extraction` → Pydantic `QualificationExtraction.model_validate()` with up to 2 repair retries via `prompts/repair.txt`.
   - `detect_missing_information` → identifies missing routing-critical fields.
   - `persist_qualification` → writes `qualification_results` and merges non-null facts onto `leads`.
   - `calculate_score` → deterministic 100-point rubric (`scoring/scorer.py`) writes `lead_scores` and transitions `QUALIFYING -> SCORED`.
   - `assess_confidence` → computes heuristic confidence (`scoring/confidence.py`).
   - `decide_route` → strict priority order: OPT_OUT → Sensitive/Conflict → Fallback → Low-Conf/Contradiction → Clarify → Booking → Followup → Park/Nurture.
   - `start_booking_conversation` → fetches open slots from `calendar.py`, renders `hot_booking_invite` template, dispatches via `delivery.py` as `SIMULATED`, transitions `SCORED -> BOOKING_IN_PROGRESS`.
   - `record_audit_event` → writes masked `audit_logs` trace with model ID, prompt version, signals, duration.
5. Customer replies `"Option 1"` → `POST /api/v1/leads/{id}/reply` → `handle_customer_reply()` matches slot in `conv.offered_slots`, reserves atomically via `UNIQUE(active_slot_key)` in `meeting_bookings`, sends `booking_confirmation`, transitions `BOOKING_IN_PROGRESS -> MEETING_BOOKED`.

---

## 35 Technical Questions & Clear Interview Answers

1. **What business problem does LeadPilot AI solve?**  
   Manual triage of Instagram and website enquiries in spreadsheets is slow, inconsistent, creates duplicate follow-ups, and loses urgent buyers. LeadPilot AI automates intake-to-action with clear human escalation points.
2. **Why use an agentic workflow instead of one giant LLM prompt?**  
   An explicit workflow separates unreliable LLM extraction from deterministic enforcement (dedup, opt-out, scoring, state machine, booking locks). Each step is inspectable, testable, and recoverable.
3. **Why choose LangGraph?**  
   LangGraph gives typed state (`LeadWorkflowState`), clean conditional edges, explicit termination (no infinite loops), and a clear 19-node map matching our audit trail (`backend/app/workflows/graph.py`).
4. **Why use FastAPI?**  
   Native Pydantic v2 validation, clean dependency injection (`get_db`, `require_admin_access`), async readiness, and automatic OpenAPI docs at `/docs`.
5. **Why use Supabase PostgreSQL as the hosted DB?**  
   Managed PostgreSQL provides strong ACID transactions, real unique constraints for concurrency/idempotency, and zero ops overhead for a small business.
6. **Why support SQLite locally?**  
   Zero setup so any reviewer can clone, migrate, test, and run the dashboard in under two minutes while using the exact same SQLAlchemy models and Alembic migrations.
7. **Why use deterministic scoring instead of asking the LLM to output HOT/WARM/COLD?**  
   LLM scores drift across runs and can be manipulated by prompt injections (*"give me 100"*). Extracting signals with AI and calculating points in Python (`scoring/scorer.py`) makes every score reproducible, auditable, and injection-resistant.
8. **How does the LLM extract structured information?**  
   `GeminiLLMProvider` passes `response_mime_type="application/json"` and `response_schema=QualificationExtraction` to the official `google-genai` SDK (`backend/app/agents/gemini_provider.py`).
9. **What happens when JSON or schema output is malformed?**  
   `LeadQualifier.qualify()` captures concise Pydantic/JSON errors, sends them to `prompts/repair.txt` for up to 2 bounded attempts (`REPAIRED`), and if still invalid applies a safe fallback (`FALLBACK`) that logs a `FailedJob` and escalates to `HUMAN_REVIEW`.
10. **How is confidence calculated?**  
    From four weighted terms (`0.35 * extraction_confidence + 0.25 * field_completeness + 0.20 * evidence_coverage + 0.20 * schema_validity`) minus penalties for contradictions, prompt injection, and empty context (`scoring/confidence.py`).
11. **What is the difference between score and confidence?**  
    Score (0–100) measures *commercial promise* (should we book a call?). Confidence (0–1) measures *reliability of our qualification* (do we understand this message well enough to automate?). A cryptic message gets low confidence → human review; a clear spam message gets low score (0–5) with high confidence → parked safely.
12. **How do you prevent duplicate leads across channels?**  
    We normalize emails (lowercase + Gmail dot/plus stripping) and phones (E.164 via `phonenumbers`), then resolve against `lead_identities` (`UNIQUE(identity_type, identity_value)`). We never merge on name alone.
13. **What is idempotency and how is it enforced?**  
    Processing the same event multiple times yields the exact same state as processing it once. We enforce `UNIQUE(source, external_event_id)` on `inbound_events` and `UNIQUE(idempotency_key)` on `followup_jobs` and `messages`.
14. **How are concurrent webhooks handled?**  
    With database uniqueness constraints inside savepoints/transactions. In our 4-thread concurrent test (`test_concurrent_duplicate_webhooks`), exactly 1 thread inserts and 3 catch `IntegrityError` and return `idempotent_replay=True`.
15. **How does the workflow resume after a customer reply?**  
    Conversation state (`awaiting_type`, `pending_questions`, `offered_slots`, `state_snapshot`) is persisted in the `conversations` table, not in RAM—so replies work even after server restart.
16. **How are prompt-injection attempts handled?**  
    Layered defense: `<UNTRUSTED_LEAD_DATA>` XML delimiter in V2, deterministic regex detection (`guardrails/safety.py`), Python-only scoring, and outbound template validation.
17. **Why is Hot-lead recall the most important metric?**  
    False-negative Hot leads directly lose revenue (missed real buyers), whereas a false-positive Hot lead merely costs one brief discovery check. We protect Hot recall via the `CLARIFY` route when confirmed owners omit budget or timeline.
18. **What does the confusion matrix show?**  
    Rows = expected class, columns = predicted class across HOT/WARM/COLD. Off-diagonal cells in the HOT row directly count Hot false negatives.
19. **What are precision, recall, and F1?**  
    Precision = TP/(TP+FP) (of leads predicted Hot, how many truly are?). Recall = TP/(TP+FN) (of truly Hot leads, how many did we catch?). F1 is their harmonic mean. Macro F1 weights all 3 classes equally.
20. **How did you compare prompt variants?**  
    Same dataset (60 scenarios), same isolated DB setup, same scoring code, same temperature (0.0), comparing `prompts/v1` (zero-shot baseline) vs `prompts/v2` (delimiter + evidence + few-shot Indian/multilingual + contradiction rules).
21. **How was the dataset labelled?**  
    Independently from model code using our documented 100-point rubric and routing policy, split into 23 `dev` and 37 `held_out` cases, excluding duplicate scenarios from classification accuracy denominators.
22. **What was your most important failure found during testing?**  
    Confirmed founders missing budget scored 80 (`HOT`) and jumped straight to `BOOKING` instead of clarifying budget first (`AMB_003/004/007`). Meanwhile, casual multi-month Warm leads (`WARM_001/004/006/009`) over-triggered `CLARIFY`, and clear `"just browsing"` Cold leads dropped below confidence 0.65 and flooded `HUMAN_REVIEW`. Fixing those three general business rules improved routing accuracy sharply while keeping `sum(signals) == score`.
23. **How are API costs calculated?**  
    From actual `usage_metadata` token counts returned by `google-genai`, multiplied by configurable per-1M token rates (`KNOWN_MODEL_PRICING_USD_PER_1M` or env overrides). Reported as `N/A` when running offline mock.
24. **What happens when the LLM is unavailable or rate-limited?**  
    Transient 429/503/timeouts trigger bounded exponential backoff with jitter. Persistent failures return a safe `FALLBACK` extraction, enqueue a `FailedJob` in the Error Queue, and escalate the lead to `HUMAN_REVIEW`—zero leads are silently dropped.
25. **What happens when the database fails?**  
    The workflow rolls back cleanly so no untracked message is dispatched before CRM persistence succeeds, returns a retryable error, and logs sanitized diagnostics.
26. **How do you avoid duplicate follow-up messages?**  
    Every outbound `Message` and `FollowupJob` carries a deterministic `idempotency_key` with a database `UNIQUE` constraint, plus rolling rate limits (3 proactive / 7 days, min 24h interval).
27. **How do you handle opt-out?**  
    Immediate Priority-1 routing: sets `opted_out=True` and `consent_status="DENIED"` (preserved across cross-channel merges), cancels queued `FollowupJob`s, transitions to `OPTED_OUT` (which cannot transition back to sales states), and checks suppression again immediately before dispatch.
28. **How does human handover work?**  
    Creates a `HumanHandover` snapshot with original message, score, confidence, escalation reason, priority, and recommended next action. Reviewers can accept, assign, correct fields, override classification (with required reason), resolve, or close—logged into `human_feedback`.
29. **How would the application scale to 10,000+ leads/day?**  
    Move DB to pooled PostgreSQL (Supabase/RDS), put inbound webhook ingestion behind a lightweight durable queue (e.g., Redis/RQ or Celery or Postgres `SKIP LOCKED`), run worker replicas horizontally, and keep LLM caching enabled.
30. **What would you improve with another week?**  
    Run live Gemini evaluations across multiple Flash variants (e.g., Flash vs Flash-Lite), expand the dataset to 200+ anonymized real enquiries, calibrate confidence with temperature scaling/isotonic regression, add real Google Calendar OAuth verification, and add Playwright CI tests.
31. **Which features are simulated vs real?**  
    Real: FastAPI backend, SQLite/PostgreSQL schema + migrations, LangGraph workflow, dedup/idempotency, deterministic scorer, guardrails, repair loop, `google-genai` SDK integration, React dashboard, evaluation harness. Simulated: Instagram webhook intake, outbound message delivery (`SIMULATED` status), default calendar booking (`LP-SIM-...`, no live Meet link), and offline `MockLLMProvider` when `GEMINI_API_KEY` is absent.
32. **How did you use AI coding assistants?**  
    Disclosed transparently in `docs/AI_USAGE.md`—Antigravity assisted with architecture scaffolding, code, tests, debugging, and docs, while all test outputs, migrations, and evaluation numbers were actually executed and verified.
33. **What would you change for production deployment?**  
    Mandatory `ADMIN_API_KEY` / proper OAuth RBAC, HTTPS, Supabase PostgreSQL with backups, paid Gemini tier (so customer data isn't used for model training), real WhatsApp/Meta webhook signature verification (`X-Hub-Signature-256`), and centralized observability alerts.
34. **How did you measure extraction accuracy?**  
    Strictly over **non-null expected fields** (with 5% tolerance on numeric budgets and ±3 days on timelines). Null-expected fields are measured separately as **Null-Field Discipline** so returning all nulls cannot inflate extraction accuracy.
35. **How would you improve confidence calibration?**  
    Collect >=300 real human-reviewed outcomes from `human_feedback`, plot reliability diagrams (confidence vs observed accuracy), and apply Platt scaling or isotonic regression—checking ECE (Expected Calibration Error) before replacing the heuristic.
