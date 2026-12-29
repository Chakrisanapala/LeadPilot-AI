# LeadPilot AI — Mini Product Requirements Document (PRD)

**Candidate:** Sanapala Chakradhar  
**Company:** Prewise Digital (AI Engineer Intern Practical Assessment)  
**Product:** LeadPilot AI — Intelligent Lead Qualification, Scoring & Sales Automation  
**Version:** 1.0  

---

## 1. Problem Statement
A small technology-services business (offering website development, mobile apps, AI automation, CRM integration, analytics dashboards, e-commerce, chatbots, and custom software) receives inbound enquiries from **Instagram** (DMs, comments, lead forms) and its **website enquiry form**. Currently, team members manually read each enquiry, judge priority inconsistently, copy records into spreadsheets, and follow up late—causing slow response times, duplicate outreach, and lost high-intent leads.

## 2. Target Users
| User Persona | Core Need |
|---|---|
| **Founder / Sales Owner** | Fast response to ready-to-buy Hot leads, visibility into conversion funnel, zero missed urgent opportunities. |
| **Sales Executive / Coordinator** | Clean deduplicated CRM, clear "Why this score?" rationale, ready-to-review escalation queue, scheduled consultations. |
| **Operations / AI Reviewer** | Audit logs, prompt versions, error queue recovery, evaluation metrics, ability to override AI misclassifications safely. |
| **Prospective Customer** | Prompt, polite, accurate responses with relevant clarifying questions—never pushy spam, never ignored complaints, instant opt-out respect. |

## 3. Product Objectives
1. **Automate intake-to-action end to end** across Instagram and Website channels without losing human oversight.
2. **Protect Hot-lead recall** so genuine high-intent buyers are never silently dropped or misclassified as Cold.
3. **Keep AI grounded and safe**: use AI only for unstructured language understanding, and enforce scoring, state transitions, deduplication, rate limits, and opt-outs strictly in deterministic Python code.
4. **Provide transparent evaluation rigor**: measure accuracy, Hot recall, extraction quality, routing, safety, latency, and cost on labelled synthetic scenarios.

## 4. Automation vs. Human Responsibilities
| Automated by LeadPilot AI | Handed Over to Humans |
|---|---|
| Multi-source ingestion & schema normalization | Complaints, legal threats, billing disputes, abusive messages |
| Event idempotency & cross-channel person deduplication | Explicit customer requests to speak with a real person |
| Structured extraction (budget, timeline, authority, service fit, multilingual phrasing) | Conflicting identity matches (e.g., email matches Lead A, phone matches Lead B) |
| Deterministic 100-point scoring & heuristic confidence calculation | Low-confidence (`< 0.65`) or contradictory enquiries |
| 1–2 targeted clarifying questions on missing critical fields | Persistent LLM/schema failures after bounded repair retries |
| Multi-turn consultation slot booking (simulated / Google Calendar adapter) | Pricing negotiation, custom proposals, discounts, delivery commitments |
| Rate-limited warm follow-ups & permanent opt-out suppression | Final lead closure, complex discovery calls, scoring weight policy updates |

## 5. Primary User Journey
1. Enquiry arrives via Instagram webhook (simulated) or Website form.
2. Normalized, deduplicated, checked for consent and safety flags.
3. Structured signals extracted by schema-validated LLM (or clearly labelled offline dev simulator) with bounded repair retries.
4. Scored deterministically (0–100) and assigned `HOT`, `WARM`, or `COLD` plus separate heuristic confidence (`0.00–1.00`).
5. Routed deterministically: **Opt-Out** → suppress; **Sensitive / Low-Confidence / Conflict** → Human Review; **Hot** → multi-turn booking; **High-potential missing budget/timeline** → 1–2 clarifying questions (rescore on reply); **Warm** → personalized follow-up; **Cold** → park or low-touch nurture.
6. Every step, transition, message, and override is logged in a PII-masked audit trail.

## 6. Functional Requirements (Summary)
- **FR1:** Unified ingestion from Instagram (DM, comment, lead form) & Website form.
- **FR2:** DB-level event idempotency (`UNIQUE(source, external_event_id)`) & cross-channel identity merging.
- **FR3:** Schema-validated Pydantic extraction with max 2 repair attempts & safe fallback.
- **FR4:** Code-enforced 15-state lifecycle machine (`NEW` through `CLOSED` / `OPTED_OUT`).
- **FR5:** Explainable 100-point rubric with verbatim evidence quotes & "Why this score?" UI.
- **FR6:** Controlled consultation slot booking preventing double-booking.
- **FR7:** Rate limits (max 3 proactive messages / 7 days, min 24h interval) & cross-channel opt-out suppression.
- **FR8:** Human Review queue with accept, assign, notes, override (with required reason), and disagreement feedback log.
- **FR9:** Error Queue supporting idempotent manual retries.
- **FR10:** Repeatable 60-scenario evaluation harness with prompt comparison and failure analysis.

## 7. Success Metrics (Proposed Business Targets vs. Measured Status)
> **Important:** Business targets below are **proposed operational KPIs** for a production pilot—NOT measured live-customer results.

| Metric | Definition | Proposed Pilot Target | Current Verification |
|---|---|---|---|
| **Speed to First Response** | Median time from inbound event to first automated ack/action | < 30 seconds | Measured locally in ms (mock) — see Evaluation Report |
| **Hot-Lead Capture Rate (Recall)** | % of genuinely Hot enquiries routed to booking or clarification | >= 95% | Verified on 60-scenario synthetic suite (offline; live Gemini pending API key) |
| **Duplicate Prevention Rate** | % of replayed events & cross-channel matches handled without dupes | 100% | Tested with unit, integration, concurrency & eval cases |
| **Opt-Out Compliance** | % of opt-out leads receiving zero further automated outreach | 100% | Hard-enforced in code + tested post-scheduling |
| **Handover Acceptance Rate** | % of escalated cases accepted as valid by human reviewers | >= 80% | Tracked via `human_feedback` table & API report |
| **Booking Conversion Rate** | % of Hot leads completing consultation slot confirmation | >= 35% | Multi-turn booking flow implemented (simulated calendar) |

## 8. Key Risks & Mitigations
| Risk | Mitigation |
|---|---|
| Prompt injection forcing HOT score or leaking secrets | Untrusted XML boundary tags + deterministic Python scoring + regex safety gate |
| Hallucinated prices, discounts, or fake Meet links | Deterministic approved templates + outbound guardrail regex check |
| False-negative Hot lead missing budget | Conservative clarification route (`CLARIFY`) before booking/parking + rescoring on reply |
| Accidental duplicate merge of two different people | Match ONLY normalized email/phone/IG ID; never merge by name alone; route conflicts to human review |
| Free-tier LLM quota exhaustion / outage | SQLite response cache + pacing + bounded retries + resumable eval + safe fallback to human review |
| Unintended real customer messaging during testing | Simulated delivery & calendar adapters by default; synthetic data only |

## 9. Explicit Scope Exclusions (v1)
- Live Meta Instagram Graph API approval / sending real DMs or WhatsApp messages.
- Automatic model fine-tuning or autonomous modification of scoring weights from feedback.
- Heavy infrastructure (microservices, Kubernetes, Kafka, vector databases / RAG).
- Payment processing, contract e-signing, or multi-tenant billing.
