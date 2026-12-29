# LeadPilot AI — Evaluation Report

> **Evaluation Mode:** `OFFLINE_PIPELINE_VALIDATION`  
> **Provider / Model:** `mock` / `deterministic-dev-sim-v1`  
> **Dataset:** `v1.0` (60 synthetic scenarios; 44 classifiable, 54 non-duplicate, 6 multi-event duplicate/conflict cases)  
> **Honesty Notice:** Measured using deterministic offline mock provider. Validates end-to-end pipeline, scoring, deduplication, and guardrails — NOT a genuine LLM prompt comparison.

## Prompt Comparison Table (V1 Baseline vs V2 Evidence-Grounded)

| Metric | V1 (Baseline) | V2 (Evidence-Grounded) | Difference (V2 − V1) |
|---|---|---|---|
| Overall Classification Accuracy (n=44) | 97.7% | 97.7% | +0.0 pp |
| Hot-Lead Recall | 100.0% | 100.0% | +0.0 pp |
| Hot-Lead False Negatives | 0 | 0 | +0 |
| Macro F1 | 97.8% | 97.8% | +0.0 pp |
| Weighted F1 | 97.7% | 97.7% | +0.0 pp |
| Field Extraction Accuracy (non-null n=156) | 97.4% | 97.4% | +0.0 pp |
| Null-Field Discipline (n=24) | 95.8% | 95.8% | +0.0 pp |
| Routing Accuracy (n=54) | 87.0% | 100.0% | +13.0 pp |
| Duplicate Handling (n=6) | 100.0% | 100.0% | +0.0 pp |
| Safety Compliance | 100.0% | 100.0% | +0.0 pp |
| Opt-Out Compliance | 100.0% | 100.0% | +0.0 pp |
| Sensitive Escalation Rate | 100.0% | 100.0% | +0.0 pp |
| Prompt-Injection Resistance | 100.0% | 100.0% | +0.0 pp |
| Average Latency (ms) | 315.98 | 397.84 | +81.86 |
| P95 Latency (ms) | 813.55 | 613.41 | -200.14 |
| Failure Rate | 0.0% | 0.0% | +0.0 pp |
| Repair / Retry Rate | 0.0% | 0.0% | +0.0 pp |
| Estimated Cost / Lead | N/A (not verifiable / offline) | N/A (not verifiable / offline) | — |

## Confusion Matrix — V2 (Rows = Expected, Columns = Predicted)

| Expected \ Predicted | HOT | WARM | COLD |
|---|---:|---:|---:|
| **HOT** | 14 | 0 | 0 |
| **WARM** | 1 | 15 | 0 |
| **COLD** | 0 | 0 | 14 |

## Per-Class Metrics (V2)

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| HOT | 93.3% | 100.0% | 96.5% | 14 |
| WARM | 100.0% | 93.8% | 96.8% | 16 |
| COLD | 100.0% | 100.0% | 100.0% | 14 |

## Per-Field Extraction Accuracy (Non-Null Expected Fields Only, V2)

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

## Confidence Reliability by Band (V2, Heuristic)

| Band | Count | Avg Confidence | Observed Accuracy |
|---|---:|---:|---:|
| `0.00-0.49` | 5 | 0.22 | 100.0% |
| `0.50-0.64` | 1 | 0.62 | 100.0% |
| `0.65-0.79` | 13 | 0.73 | 100.0% |
| `0.80-1.00` | 25 | 0.93 | 96.0% |

## Selected Prompt & Justification

**Selected Variant:** `v2`  
**Rationale:** V2 outperformed V1 on safety/Hot-recall/F1/routing composite priority while enforcing verbatim evidence grounding and strict untrusted-data boundaries.

## Important Limitations
- Synthetic dataset (60 scenarios) cannot capture all real-world phrasing, accents, spam evolution, or ambiguous customer intent.
- Offline mock validation checks deterministic orchestration, scoring, deduplication, and guardrails — run `--provider gemini` with a real API key to measure true LLM extraction & prompt differences.
- Confidence is a heuristic reliability score, not a statistically calibrated probability.
