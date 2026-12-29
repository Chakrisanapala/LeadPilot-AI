# LeadPilot AI — Failure Analysis (OFFLINE_PIPELINE_VALIDATION)

**Run Timestamp (UTC):** 2026-12-29T04:30:39.334630+00:00  
**V1 Failures:** 8 / 60  
**V2 Failures:** 1 / 60

## V2 Failed Cases

### `AMB_007` (ambiguous_incomplete, split=`held_out`)
- **Sanitized Input:** I am the owner of Subramanian Exports. We have allocated 1 lakh INR for a new export website. Ready to discuss when you are free.
- **Expected:** class=`WARM`, route=`CLARIFY`, flags=`[]`
- **Actual:** class=`HOT`, route=`CLARIFY`, score=`77`, confidence=`0.93`, flags=`[]`
- **Rationale:** Owner with 1L budget missing timeline -> clarify timeline to confirm Hot vs Warm.
- **Status:** Recorded from actual run — inspect extracted fields in JSON results to propose targeted fix.

## V1-Only Failures (Resolved or Differs in V2)

- **`WARM_001`** (clearly_warm): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.59) — **Resolved in V2**
- **`WARM_004`** (clearly_warm): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.59) — **Resolved in V2**
- **`WARM_006`** (clearly_warm): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.59) — **Resolved in V2**
- **`WARM_009`** (clearly_warm): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.59) — **Resolved in V2**
- **`AMB_007`** (ambiguous_incomplete): expected `WARM`/`CLARIFY`, got `HOT`/`CLARIFY` (conf=0.72) — **Still fails in V2**
- **`NOISY_003`** (noisy_real_world): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.55) — **Resolved in V2**
- **`NOISY_005`** (noisy_real_world): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.63) — **Resolved in V2**
- **`NOISY_007`** (noisy_real_world): expected `WARM`/`FOLLOWUP`, got `WARM`/`HUMAN_REVIEW` (conf=0.63) — **Resolved in V2**
