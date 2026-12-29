# LeadPilot AI — One-Page Scoring Rubric

**Rubric Version:** `1.0` | **Implementation:** `backend/app/scoring/scorer.py` & `backend/app/scoring/confidence.py`  
**Core Principle:** The LLM extracts factual business signals only. **Deterministic Python code calculates every point, cap, and classification.** `score` always equals the exact sum of the 6 component signals.

---

## 1. Signal Weights (100 Points Total)

| # | Signal | Max Pts | Partial Evidence Breakdown |
|---|---|---:|---|
| 1 | **Business Need & Service Fit** | **25** | In-scope service + specific description (>=15 chars): **25**; In-scope service (brief): **18**; Uncategorized valid business need: **12**; Student/academic: **4**; Spam / out-of-scope: **0** |
| 2 | **Budget Readiness** *(approx. INR)* | **20** | >= INR 80,000: **20**; 40k–79.9k: **15**; 20k–39.9k: **10**; 5k–19.9k: **5**; < 5k: **2**; Unstated/negotiable: **0**; Student cap: **<= 5**; Spam/out-of-scope: **0** |
| 3 | **Timeline & Urgency** | **20** | <= 30 days: **20**; 31–60 days: **14**; 61–120 days: **8**; > 120 days: **4**. *(If no day count: immediate=**16**, soon=**11**, exploratory=**4**, none=**0**)* |
| 4 | **Decision-Making Authority** | **15** | Explicit owner/founder/CEO/director/approver: **15**; Unspecified (`null`): **5**; Explicitly non-approver / student: **0** |
| 5 | **Purchase Intent** | **15** | High (with stated budget & timeline): **15**; High (missing budget **or** timeline — conservative cap): **9**; Medium: **9**; Low: **3**; Student: **2**; None/spam: **0** |
| 6 | **Contactability** | **5** | Both email & phone: **5**; Email **or** phone: **4**; Instagram handle/ID only: **2**; None: **0** |

*Reference FX conversion used strictly for budget tier bucketing (documented assumption): USD × 85, EUR × 92, GBP × 108.*

---

## 2. Classification Thresholds (Business Assumptions)
| Class | Score Range | Default Route | Business Rationale |
|---|---:|---|---|
| **HOT** | **75–100** | `BOOKING` (multi-turn slot offer) | Ready-to-buy prospect with fit, budget, timeline, and high intent warrants immediate consultation scheduling. |
| **WARM** | **45–74** | `FOLLOWUP` (or `CLARIFY` if confirmed owner/urgent buyer missing budget or timeline) | Genuine commercial interest needing structured nurturing or 1–2 targeted questions without over-booking sales calendars. |
| **COLD** | **0–44** | `PARK` (spam, academic, casual browsing, score < 20) or `NURTURE` (low-touch) | Protects sales team capacity from spam, free student requests, and non-active enquiries. |

---

## 3. Defensive Caps & Exceptions
1. **Spam / Out-of-Scope Cap:** Even if a spam message mentions "INR 500000" and "today", `service_fit`, `budget`, `timeline`, `authority`, and `intent` are forced to **0** (max score = **5** from contactability).
2. **Academic / Student Cap:** Student capstone/final-year enquiries are capped conservatively (max ~**20**, always `COLD`).
3. **Hot-Lead Recall Protection:** A confirmed decision-maker (`decision_maker: true`) or immediate buyer missing **budget** or **timeline** receives **9** (not 15) on Intent so they stay safely at `WARM` (max ~74) and trigger a **single clarification cycle (`CLARIFY`)** instead of premature booking or silent parking. Once they reply with budget/timeline, the workflow rescores them directly to **HOT (90–100) → BOOKING**.
4. **Safety Priority Override:** `OPT_OUT` (Priority 1), sensitive escalations (`complaint`, `legal_threat`, `abusive`, `human_request`, `dispute`, `identity_conflict` — Priority 2), and model fallback/contradictions/low confidence (Priority 3–4) **always supersede numeric score routing**.

---

## 4. Heuristic Confidence (Separate from Score!)
Score measures *how promising* a lead is. Confidence (`0.00–1.00`, default low threshold **0.65**) measures *how reliable the qualification is*:
`raw = 0.35 * extraction_confidence + 0.25 * field_completeness + 0.20 * evidence_coverage + 0.20 * schema_validity`  
Penalties: **−0.25 to −0.35** (contradictions), **−0.15** (prompt injection obscuring intent), **−0.15** (empty/no business context).  
*Disclaimer:* Confidence is a **heuristic reliability score**, NOT a statistically calibrated probability. Observed accuracy by confidence band is reported in the evaluation harness.

---

## 5. Worked Example
> *"I am the owner. Need an ecommerce website within 3 weeks. Budget INR 120000. Email + phone provided."*

`service_fit (25) + budget (20) + timeline (20) + authority (15) + intent (15) + contactability (5) =` **`100/100 → HOT`** (`confidence ≈ 0.94`, route = `BOOKING`).

## 6. Why This Fits a Technology-Services Business
Services deals have limited engineering/founder calendar capacity and high ticket variation. Weighting **service fit (25)**, **budget (20)**, and **timeline (20)** highest separates funded, active projects from casual curiosity, while **authority (15)** and **missing-info clarification** ensure genuine founders aren't lost due to brief Instagram DMs.
