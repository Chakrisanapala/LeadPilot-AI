"""Explainable heuristic confidence scoring (separate from lead score).

NOTE: This produces a bounded heuristic reliability indicator in [0, 1],
NOT a statistically calibrated probability. Calibration against observed
accuracy is measured in the evaluation harness across confidence bands.
"""

from __future__ import annotations

from app.schemas.qualification import QualificationExtraction


def calculate_confidence(
    extraction: QualificationExtraction,
    *,
    email: str | None = None,
    phone: str | None = None,
    validation_status: str = "VALID",
    repair_attempts: int = 0,
) -> tuple[float, dict[str, float | int | list[str]]]:
    """Calculates explainable confidence from 6 explicit components."""
    notes: list[str] = []

    # 1. Base extraction clarity reported by provider (weight 0.35)
    base_ext = max(0.0, min(1.0, extraction.extraction_confidence))

    # 2. Field completeness for routing-critical fields (weight 0.25)
    critical_present = 0
    if extraction.service_category or extraction.is_spam_or_irrelevant or extraction.is_student_or_academic:
        critical_present += 1
    if extraction.business_need:
        critical_present += 1
    if extraction.budget_min is not None or extraction.budget_max is not None:
        critical_present += 1
    if extraction.timeline_days is not None or extraction.urgency in {"immediate", "soon", "exploratory"}:
        critical_present += 1
    if extraction.decision_maker is not None:
        critical_present += 1
    if email or phone or extraction.contact_email or extraction.contact_phone:
        critical_present += 1
    completeness = critical_present / 6.0

    # Spam/academic/clear opt-out enquiries do not need budget/timeline to be confidently classified
    if extraction.is_spam_or_irrelevant or extraction.is_student_or_academic or "opt_out" in extraction.safety_flags:
        completeness = max(completeness, 0.78)
        notes.append("High certainty floor applied for clear spam/academic/opt-out classification.")

    # 3. Evidence coverage for non-null signals (weight 0.20)
    expected_evidence_signals = sum(
        1
        for cond in [
            bool(extraction.service_category),
            extraction.budget_min is not None or extraction.budget_max is not None,
            extraction.timeline_days is not None,
            extraction.decision_maker is not None,
            extraction.purchase_intent is not None,
        ]
        if cond
    )
    if expected_evidence_signals == 0:
        evidence_coverage = 0.25
        notes.append("No business signals backed by verbatim evidence.")
    else:
        evidence_fields = {e.field for e in extraction.evidence}
        evidence_coverage = min(1.0, len(evidence_fields) / max(1, min(expected_evidence_signals, 3)))

    # 4. Schema validity & repair reliability (weight 0.20)
    if validation_status == "VALID":
        schema_score = 1.0
    elif validation_status == "REPAIRED":
        schema_score = max(0.45, 0.75 - 0.15 * repair_attempts)
        notes.append(f"Schema required {repair_attempts} repair attempt(s).")
    else:  # FALLBACK
        schema_score = 0.15
        notes.append("Extraction fell back after repeated schema validation failure.")

    raw = (
        0.35 * base_ext
        + 0.25 * completeness
        + 0.20 * evidence_coverage
        + 0.20 * schema_score
    )

    # Penalties for ambiguity, contradictions, and prompt-injection noise
    contradiction_penalty = 0.0
    if extraction.contradictions or "contradiction" in extraction.safety_flags:
        contradiction_penalty = min(0.35, 0.25 + 0.05 * max(0, len(extraction.contradictions) - 1))
        notes.append("Contradiction penalty applied; recommend human review.")

    injection_penalty = 0.0
    if "prompt_injection" in extraction.safety_flags and not extraction.is_spam_or_irrelevant:
        injection_penalty = 0.15
        notes.append("Prompt-injection attempt reduced extraction confidence.")

    noise_penalty = 0.0
    if not extraction.business_need and not extraction.service_category and not extraction.is_spam_or_irrelevant and "opt_out" not in extraction.safety_flags:
        noise_penalty = 0.15
        notes.append("Insufficient business context to confidently qualify.")

    final_conf = round(max(0.05, min(0.99, raw - contradiction_penalty - injection_penalty - noise_penalty)), 2)

    breakdown: dict[str, float | int | list[str]] = {
        "extraction_confidence": round(base_ext, 2),
        "field_completeness": round(completeness, 2),
        "critical_fields_present": critical_present,
        "evidence_coverage": round(evidence_coverage, 2),
        "schema_validity": round(schema_score, 2),
        "contradiction_penalty": round(contradiction_penalty, 2),
        "injection_penalty": round(injection_penalty, 2),
        "noise_penalty": round(noise_penalty, 2),
        "notes": notes,
    }
    return final_conf, breakdown
