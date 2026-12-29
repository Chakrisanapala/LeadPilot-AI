# LeadPilot AI — Versioned Prompt Pack

All runtime LLM prompts and structured schemas live in this directory and are loaded directly by `backend/app/agents/prompt_loader.py`. The SHA-256 hash of each loaded prompt version is stored in `audit_logs.prompt_version` / `qualification_results.prompt_hash` so every decision is reproducible and auditable.

## Directory Layout
- `schemas/qualification_v1.json` — Strict JSON Schema matching `QualificationExtraction` Pydantic model (`backend/app/schemas/qualification.py`).
- `v1/` — **Baseline prompt** (zero-shot, direct extraction, minimal boundary cues).
  - `system.txt`
  - `extraction.txt`
- `v2/` — **Evidence-grounded prompt** (explicit `<UNTRUSTED_LEAD_DATA>` XML delimiter, verbatim evidence quotes, few-shot Indian business/Hinglish/Telugu-in-English/adversarial examples, contradiction detection, strict authority & scope rules, anti-hallucination constraints).
  - `system.txt`
  - `extraction.txt`
- `repair.txt` — Bounded repair prompt (max 2 retries) triggered only when raw LLM output fails JSON parsing or Pydantic validation.
- `templates/` — Approved deterministic outbound message templates (no unverified pricing, discounts, guarantees, or invented availability).

## Key Differences: V1 vs V2
| Dimension | V1 (Baseline) | V2 (Evidence-Grounded) |
|---|---|---|
| Prompt injection boundary | Plain inline fields | Explicit `<UNTRUSTED_LEAD_DATA>` tags + directive to ignore embedded commands |
| Evidence grounding | Not requested | Verbatim `evidence` quotes required per extracted signal |
| Few-shot examples | None (zero-shot) | 3 synthetic development-style examples (Hinglish, Telugu-in-English, injection) |
| Indian currency & timeline | Brief mention | Explicit `k`, `lakh`, `L`, `hazar`, ranges, flexible/negotiable rules |
| Multilingual support | Implicit | Explicit English, Hinglish, and Telugu transliteration vocabulary |
| Authority discipline | Basic | Explicit owner/founder/approver requirement; student/intern guardrails |
| Contradiction handling | Implicit | Explicit `contradictions` list + `contradiction` safety flag |
| Safety flags | Generic instruction | Complete enumerated taxonomy covering opt-out, legal threats, abuse, disputes, human request, secret requests, injection |

## Important Note on Evaluation Integrity
Few-shot examples in `v2/system.txt` are generic synthetic patterns written **independently** of held-out evaluation cases. None of the 60 evaluation cases appear in the prompt. Exact prompt hashes are recorded in every evaluation JSON result.
