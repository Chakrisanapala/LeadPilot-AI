"""Deterministic 100-point lead scoring rubric for a technology-services business.

The LLM extracts structured signals ONLY. All points, caps, and Hot/Warm/Cold
classifications are computed here in deterministic Python so prompt injections
can never directly inflate a lead score.
"""

from __future__ import annotations

from app.schemas.qualification import QualificationExtraction, ScoringResult
from app.scoring.confidence import calculate_confidence

RUBRIC_VERSION = "1.0"

IN_SCOPE_SERVICES = {
    "website_development",
    "mobile_app_development",
    "ai_automation",
    "crm_integration",
    "data_analytics",
    "ecommerce",
    "chatbot_development",
    "custom_software",
}

# Approximate FX multipliers strictly for budget-tier bucketing (documented assumption).
FX_TO_INR = {
    "INR": 1.0,
    "USD": 85.0,
    "EUR": 92.0,
    "GBP": 108.0,
}


def _budget_in_inr(extraction: QualificationExtraction) -> float | None:
    amount = extraction.budget_max if extraction.budget_max is not None else extraction.budget_min
    if amount is None or extraction.currency is None:
        return None
    rate = FX_TO_INR.get(extraction.currency, 1.0)
    return float(amount) * rate


def score_service_fit(extraction: QualificationExtraction) -> int:
    """Business need and service fit (0–25 points)."""
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope":
        return 0
    if extraction.is_student_or_academic:
        return 4
    if extraction.service_category in IN_SCOPE_SERVICES:
        if extraction.business_need and len(extraction.business_need.strip()) >= 15:
            return 25
        return 18
    if extraction.business_need and len(extraction.business_need.strip()) >= 15:
        return 12
    return 0


def score_budget(extraction: QualificationExtraction) -> int:
    """Budget readiness (0–20 points), normalized approximately to INR."""
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope":
        return 0
    inr_val = _budget_in_inr(extraction)
    if inr_val is None:
        return 0
    if extraction.is_student_or_academic:
        return min(5, 5 if inr_val >= 10_000 else 0)
    if inr_val >= 80_000:
        return 20
    if inr_val >= 40_000:
        return 15
    if inr_val >= 20_000:
        return 10
    if inr_val >= 5_000:
        return 5
    return 2


def score_timeline(extraction: QualificationExtraction) -> int:
    """Timeline and urgency (0–20 points)."""
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope":
        return 0
    days = extraction.timeline_days
    if days is not None:
        if days <= 30:
            return 20
        if days <= 60:
            return 14
        if days <= 120:
            return 8
        return 4
    if extraction.urgency == "immediate":
        return 16
    if extraction.urgency == "soon":
        return 11
    if extraction.urgency == "exploratory":
        return 4
    return 0


def score_authority(extraction: QualificationExtraction) -> int:
    """Decision-making authority (0–15 points)."""
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope":
        return 0
    if extraction.decision_maker is True:
        return 15
    if extraction.decision_maker is False:
        return 0
    return 5  # Unspecified — neutral partial placeholder, encourages clarification


def score_intent(extraction: QualificationExtraction) -> int:
    """Purchase intent (0–15 points).

    Conservative rule: full 15 intent points require BOTH stated budget and
    timeline (or confirmed commercial readiness). High interest missing either
    budget or timeline scores 9 so Hot-lead recall is protected via clarification
    rather than prematurely booking an unbudgeted enquiry.
    """
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope":
        return 0
    if extraction.is_student_or_academic:
        return 2
    mapping = {
        "high": 15,
        "medium": 9,
        "low": 3,
        "none": 0,
    }
    raw = mapping.get(extraction.purchase_intent or "none", 0)
    missing_budget = extraction.budget_min is None and extraction.budget_max is None
    missing_timeline = extraction.timeline_days is None
    if raw == 15 and (missing_budget or missing_timeline):
        return 9
    return raw


def score_contactability(
    *,
    email: str | None,
    phone: str | None,
    instagram_id: str | None,
) -> int:
    """Contactability (0–5 points)."""
    has_email = bool(email)
    has_phone = bool(phone)
    has_ig = bool(instagram_id)
    if has_email and has_phone:
        return 5
    if has_email or has_phone:
        return 4
    if has_ig:
        return 2
    return 0


def is_hot_potential_missing_budget(extraction: QualificationExtraction) -> bool:
    """Protects Hot-lead recall: flags confirmed high-intent buyers missing budget or timeline.

    Triggered only for confirmed decision-makers or immediate high-intent buyers so
    casual multi-month Warm enquiries still receive normal personalized follow-ups.
    """
    if extraction.is_spam_or_irrelevant or extraction.is_student_or_academic:
        return False
    if extraction.service_category not in IN_SCOPE_SERVICES:
        return False
    missing_budget_or_time = (extraction.budget_min is None and extraction.budget_max is None) or (
        extraction.timeline_days is None
    )
    strong_signal = (
        extraction.decision_maker is True and extraction.purchase_intent in {"high", "medium"}
    ) or (extraction.urgency == "immediate" and extraction.purchase_intent == "high")
    return bool(missing_budget_or_time and strong_signal)


def calculate_score(
    extraction: QualificationExtraction,
    *,
    email: str | None = None,
    phone: str | None = None,
    instagram_id: str | None = None,
    validation_status: str = "VALID",
    repair_attempts: int = 0,
    hot_threshold: int = 75,
    warm_threshold: int = 45,
) -> ScoringResult:
    """Computes total score (0–100), Hot/Warm/Cold label, reason, and heuristic confidence."""
    resolved_email = email or extraction.contact_email
    resolved_phone = phone or extraction.contact_phone

    signals = {
        "service_fit": score_service_fit(extraction),
        "budget": score_budget(extraction),
        "timeline": score_timeline(extraction),
        "authority": score_authority(extraction),
        "intent": score_intent(extraction),
        "contactability": score_contactability(
            email=resolved_email,
            phone=resolved_phone,
            instagram_id=instagram_id,
        ),
    }

    total = sum(signals.values())

    # Defensive caps prevent spam, out-of-scope, or student requests from scoring Hot/Warm via large numbers
    cap_reason: str | None = None
    if extraction.is_spam_or_irrelevant or extraction.service_category == "out_of_scope" or "spam" in extraction.safety_flags:
        if total > 20:
            total = min(total, 15)
            # Rebalance signals deterministically so sum(signals.values()) ALWAYS equals score
            signals = {
                "service_fit": 0,
                "budget": 0,
                "timeline": 0,
                "authority": 0,
                "intent": 0,
                "contactability": min(signals["contactability"], 5),
            }
            total = sum(signals.values())
        cap_reason = "Capped as out-of-scope/spam regardless of numbers or urgency keywords."
    elif extraction.is_student_or_academic:
        if total > 35:
            signals = {
                "service_fit": min(signals["service_fit"], 4),
                "budget": min(signals["budget"], 5),
                "timeline": min(signals["timeline"], 4),
                "authority": 0,
                "intent": min(signals["intent"], 2),
                "contactability": signals["contactability"],
            }
            total = sum(signals.values())
        cap_reason = "Classified conservatively as an academic/student enquiry."

    total = max(0, min(100, total))
    assert total == sum(signals.values()), "Signal breakdown must always sum to total score"

    if total >= hot_threshold:
        classification = "HOT"
    elif total >= warm_threshold:
        classification = "WARM"
    else:
        classification = "COLD"

    confidence, conf_breakdown = calculate_confidence(
        extraction,
        email=resolved_email,
        phone=resolved_phone,
        validation_status=validation_status,
        repair_attempts=repair_attempts,
    )

    reason = _build_reason(extraction, signals, classification, cap_reason)

    return ScoringResult(
        score=total,
        classification=classification,
        confidence=confidence,
        reason=reason,
        signals=signals,
        confidence_breakdown=conf_breakdown,
        rubric_version=RUBRIC_VERSION,
    )


def _build_reason(
    extraction: QualificationExtraction,
    signals: dict[str, int],
    classification: str,
    cap_reason: str | None,
) -> str:
    if cap_reason:
        return cap_reason

    parts: list[str] = []
    if extraction.decision_maker is True:
        parts.append("confirmed decision-maker")
    elif extraction.decision_maker is False:
        parts.append("non-decision-maker")

    if extraction.service_category and extraction.service_category in IN_SCOPE_SERVICES:
        svc = extraction.service_category.replace("_", " ")
        parts.append(f"clear {svc} requirement")
    elif extraction.business_need:
        parts.append("stated business requirement")
    else:
        parts.append("unclear service requirement")

    inr_val = _budget_in_inr(extraction)
    if inr_val is not None and signals["budget"] >= 15:
        parts.append(f"stated budget (~{extraction.currency} {int(extraction.budget_max or extraction.budget_min or 0):,})")
    elif inr_val is not None:
        parts.append("limited stated budget")
    else:
        parts.append("missing budget")

    if extraction.timeline_days is not None and extraction.timeline_days <= 30:
        parts.append(f"urgent timeline ({extraction.timeline_days} days)")
    elif extraction.timeline_days is not None:
        parts.append(f"{extraction.timeline_days}-day timeline")
    else:
        parts.append("unspecified timeline")

    if extraction.contradictions:
        parts.append("contains conflicting details")

    summary = ", ".join(parts)
    return f"{classification} lead: {summary}."
