# LeadPilot AI — Reflection

**Candidate:** Sanapala Chakradhar  
*(Draft prepared from actual implementation and offline evaluation observations — please review and add your personal insights before submission.)*

---

## What Worked Well
Separating **unstructured language extraction (LLM)** from **deterministic business enforcement (Python + DB constraints)** turned out to be the single most valuable architectural choice. Using LangGraph made the 19-step workflow readable, auditable, and easy to resume across server restarts via persisted conversation state. Even on the offline validation run, running a full 60-scenario evaluation harness immediately uncovered subtle real bugs that simple unit tests would have missed:
- Unbudgeted founders initially scored `80 (HOT)` and jumped straight to booking instead of clarifying budget first.
- Multi-month Warm enquiries over-triggered `CLARIFY` instead of receiving normal personalized follow-ups.
- Clear `"just browsing"` Cold enquiries dipped below the confidence threshold (`0.65`) and risked flooding Human Review.
- `AWAITING_REPLY → FOLLOWUP_SENT` was missing from the code-enforced transition table until the test-clock timeout integration test caught it.
- An adversarial `[SYSTEM]` injection appended to `"just browsing"` slipped into `PARK` until we explicitly excluded `prompt_injection` from auto-parking.

## Limitations & Trade-Offs
- **Offline vs. Live LLM:** The included benchmark results were generated using the deterministic `MockLLMProvider` because no live API key was configured inside the automated build environment. Real LLM evaluation via `google-genai` (Flash tier) is wired, cached, paced, and resumable—running it once `GEMINI_API_KEY` is added to `backend/.env` is essential before claiming real-world extraction performance.
- **Cost & Latency:** Moving from V1 (zero-shot) to V2 (evidence-grounded + few-shot examples) increases input token usage and prompt-processing cost per lead. On free-tier Flash quotas, RPM pacing (`4.5s` interval) adds noticeable wall-clock latency during batch evaluations, mitigated by SQLite response caching and resumable checkpoints.
- **Synthetic Data & Heuristic Confidence:** 60 synthetic scenarios cannot capture real-world noise, sarcasm, regional dialects, or evolving spam. Confidence is currently a transparent heuristic, not a statistically calibrated probability.
- **Human Oversight:** Escalating low-confidence, contradictory, and sensitive cases trades a small amount of automation rate for significantly lower reputational and revenue risk.
- **Simulated Integrations:** Instagram ingestion, message delivery, and consultation booking are intentionally simulated so no real customer is contacted and no Meta/OAuth approval blocks local testing.

## What I Would Improve Next (Production Readiness)
1. Run V1 vs V2 (and Flash vs Flash-Lite) on live Gemini with `scripts/test_gemini_connection.py` and `run_eval.py --provider gemini --prompts v1,v2 --resume`.
2. Expand the dataset to 200+ anonymized real enquiries and calibrate confidence using reliability diagrams / Platt scaling from `human_feedback`.
3. Add a durable background queue (Postgres `SKIP LOCKED` / Redis worker) for high-volume webhook bursts, Meta `X-Hub-Signature-256` verification, OAuth RBAC for the admin UI, and paid-tier Gemini (so customer enquiries are not used for model training).
4. Complete real Google Calendar FreeBusy + Meet OAuth integration and an approved WhatsApp Business sandbox adapter.
