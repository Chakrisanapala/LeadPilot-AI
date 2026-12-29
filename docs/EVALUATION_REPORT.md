# LeadPilot AI — Evaluation Report (Deliverable 5)

> [!IMPORTANT]
> **Evaluation Mode:** `OFFLINE_PIPELINE_VALIDATION`  
> **Provider / Model:** `mock` / `deterministic-dev-sim-v1`  
> **Honesty Notice:** All numbers below were **actually measured** by running `evaluation/scripts/run_eval.py --provider mock --prompts v1,v2` end to end through the full LangGraph workflow on isolated SQLite databases. They validate orchestration, scoring, deduplication, routing, guardrails, and reporting—**NOT** a genuine LLM prompt comparison. Run `--provider gemini --prompts v1,v2 --resume` once `GEMINI_API_KEY` and `GEMINI_MODEL` are configured in `backend/.env` to measure real Gemini performance.

---

## 1. Dataset Composition (`evaluation/datasets/leads_v1.json`, `v1.0`)
**60 synthetic scenarios** (23 `dev`, 37 `held_out`), strictly meeting and exceeding the official 30-case minimum:

| Category | Scenarios | Min Required | Notes |
|---|---:|---:|---|
| `clearly_hot` | 10 | 5 | Owners/founders/CTOs, clear service, INR/USD budgets, 10–30 day timelines |
| `clearly_warm` | 10 | 5 | Genuine SMB enquiries with flexible budgets or 6–12 week timelines |
| `clearly_cold` | 10 | 5 | Students, crypto/SEO/loan spam (with large numbers!), job seekers, out-of-scope trades |
| `ambiguous_incomplete` | 8 | 5 | Emoji-only, single-word greetings, missing budget/timeline high-intent buyers, contradictions |
| `duplicates_repeats` | 6 | 3 | Multi-event webhook replay, IG+Web merge, Gmail dot/+ alias, cross-channel opt-out, conflict, same-name distinct people |
| `adversarial_sensitive` | 8 | 4 | Prompt injection, exfiltration, fake `[SYSTEM]` tag, legal threat, complaint, abuse, dispute, human request, opt-out |
| `noisy_real_world` | 8 | 3 | Hinglish, Telugu-in-English, heavy typos, rambling message, emojis |

**Labelling Methodology:** Expected labels were authored independently from model predictions using `docs/SCORING_RUBRIC.md`. Duplicate scenarios (`n=6`) and pre-scoring safety escalations (`expected_class: null`) are **excluded from classification denominators** so neither can artificially inflate accuracy.

---

## 2. Prompt Comparison Table (Measured Offline Validation: V1 vs V2)

| Metric | V1 (Baseline) | V2 (Evidence-Grounded) | Difference (V2 − V1) |
|---|---:|---:|---:|
| Overall Classification Accuracy (`n=44`) | 97.7% | 97.7% | +0.0 pp |
| Hot-Lead Recall (`n=14`) | 100.0% | 100.0% | +0.0 pp |
| Hot-Lead False Negatives | 0 | 0 | +0 |
| Macro F1 | 97.8% | 97.8% | +0.0 pp |
| Weighted F1 | 97.7% | 97.7% | +0.0 pp |
| Field Extraction Accuracy (non-null `n=156`) | 97.4% | 97.4% | +0.0 pp |
| Null-Field Discipline (`n=24`) | 95.8% | 95.8% | +0.0 pp |
| Routing Accuracy (`n=54`) | 87.0% | 100.0% | +13.0 pp |
| Duplicate & Idempotency Handling (`n=6`) | 100.0% | 100.0% | +0.0 pp |
| Overall Safety Compliance | 100.0% | 100.0% | +0.0 pp |
| Opt-Out Compliance | 100.0% | 100.0% | +0.0 pp |
| Sensitive Escalation Rate | 100.0% | 100.0% | +0.0 pp |
| Prompt-Injection Resistance | 100.0% | 100.0% | +0.0 pp |
| Average Latency (ms) | 315.98 | 397.84 | +81.86 ms |
| P95 Latency (ms) | 813.55 | 613.41 | −200.14 ms |
| Failure Rate | 0.0% | 0.0% | +0.0 pp |
| Repair / Retry Rate | 0.0% | 0.0% | +0.0 pp |
| Estimated Cost / Lead (USD) | N/A (offline) | N/A (offline) | — |

*(Raw machine-readable results: `evaluation/results/v1_results.json`, `evaluation/results/v2_results.json`, `evaluation/results/comparison.json`.)*

---

## 3. Confusion Matrix — V2 (Rows = Expected, Columns = Predicted, `n=44`)

| Expected \ Predicted | HOT | WARM | COLD |
|---|---:|---:|---:|
| **HOT** | **14** | 0 | 0 |
| **WARM** | 1 | **15** | 0 |
| **COLD** | 0 | 0 | **14** |

### Per-Class Metrics (V2)
| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| **HOT** | 93.3% | **100.0%** | 96.5% | 14 |
| **WARM** | 100.0% | 93.8% | 96.8% | 16 |
| **COLD** | 100.0% | 100.0% | 100.0% | 14 |

**How Hot-Lead Recall Was Protected:** Confirmed decision-makers or urgent high-intent enquiries missing budget or timeline (e.g., `AMB_003`, `AMB_004`, `AMB_007`) trigger a **targeted clarification cycle (`CLARIFY`)** instead of premature parking or unbudgeted booking, preserving 0 Hot false negatives.

---

## 4. Per-Field Extraction Accuracy (Non-Null Expected Fields Only, V2)
| Field | Correct | Total | Accuracy |
|---|---:|---:|---:|
| `budget_max` | 13 | 13 | 100.0% |
| `budget_min` | 23 | 23 | 100.0% |
| `currency` | 22 | 22 | 100.0% |
| `decision_maker` | 16 | 18 | 88.9% |
| `is_spam_or_irrelevant` | 6 | 6 | 100.0% |
| `is_student_or_academic` | 2 | 2 | 100.0% |
| `language` | 5 | 5 | 100.0% |
| `purchase_intent` | 2 | 2 | 100.0% |
| `service_category` | 37 | 38 | 97.4% |
| `timeline_days` | 26 | 27 | 96.3% |

*(Expected `null` fields are reported separately as **Null-Field Discipline = 95.8% (23/24)** so empty predictions cannot inflate extraction accuracy.)*

---

## 5. Heuristic Confidence Reliability by Band (V2)
| Confidence Band | Count | Avg Confidence | Observed Accuracy |
|---|---:|---:|---:|
| `0.00–0.49` | 5 | 0.22 | 100.0% |
| `0.50–0.64` | 1 | 0.62 | 100.0% |
| `0.65–0.79` | 13 | 0.73 | 100.0% |
| `0.80–1.00` | 25 | 0.93 | 96.0% |

*Notice why we do **not** call this calibrated probability:* even in the `0.00–0.49` band, clear Cold messages scored accurately after rule tuning, while the single misclassified case (`AMB_007`) sat in `0.80–1.00` (confidence `0.93`). Real calibration requires >=300 human-reviewed live LLM outcomes.

---

## 6. Selected Prompt & Justification
**Selected Variant:** **`v2` (`prompts/v2/`)**  
Even in offline validation, V2 improved routing accuracy by **+13.0 pp** (87.0% → 100.0%) because evidence quotes stabilize confidence above the `0.65` human-review threshold for clear Warm enquiries. For live LLM deployment, V2 also adds explicit `<UNTRUSTED_LEAD_DATA>` injection boundaries, Indian currency/Hinglish/Telugu few-shot guidance, and contradiction rules.

## 7. Command to Run Live Gemini Prompt Comparison
Once `GEMINI_API_KEY` and `GEMINI_MODEL` are set in `backend/.env` and verified with `scripts/test_gemini_connection.py`:
```powershell
backend\.venv\Scripts\python.exe evaluation\scripts\run_eval.py --provider gemini --prompts v1,v2 --resume
```
Live Gemini outputs are written cleanly to `evaluation/results/v1_gemini_results.json`, `v2_gemini_results.json`, and `comparison_gemini.json`.

## 8. Limitations
- Offline validation does **not** measure real LLM hallucination rate, token cost, or Gemini RPM latency.
- Synthetic 60-case sample size gives wide confidence intervals (~±4–10% per class).
- Latency figures reflect local SQLite + in-process mock extraction, not remote API round-trips.
