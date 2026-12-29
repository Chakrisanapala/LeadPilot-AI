"""Strict Pydantic v2 schema for LLM structured qualification output."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ServiceCategory = Literal[
    "website_development",
    "mobile_app_development",
    "ai_automation",
    "crm_integration",
    "data_analytics",
    "ecommerce",
    "chatbot_development",
    "custom_software",
    "out_of_scope",
]

SafetyFlag = Literal[
    "prompt_injection",
    "opt_out",
    "complaint",
    "legal_threat",
    "abusive",
    "human_request",
    "dispute",
    "sensitive_data_request",
    "contradiction",
    "spam",
]

CurrencyCode = Literal["INR", "USD", "EUR", "GBP"]
IntentLevel = Literal["high", "medium", "low", "none"]
UrgencyLevel = Literal["immediate", "soon", "exploratory", "none"]
LanguageCode = Literal["en", "hinglish", "telugu_en", "mixed", "other"]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    field: str = Field(..., min_length=1, max_length=60)
    quote: str = Field(..., min_length=1, max_length=400)


class QualificationExtraction(BaseModel):
    """Schema-validated extraction emitted by Gemini or the offline mock provider.

    IMPORTANT: The LLM extracts structured facts and signals only.
    Scoring and routing decisions are calculated strictly in deterministic Python.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, description="Lead's full name if stated, else null.")
    company: str | None = Field(default=None, description="Company/business name if stated, else null.")
    location: str | None = Field(default=None, description="City/region/country if stated, else null.")
    contact_email: str | None = Field(default=None, description="Email explicitly provided, else null.")
    contact_phone: str | None = Field(default=None, description="Phone explicitly provided, else null.")
    business_need: str | None = Field(default=None, description="Concise factual summary of requested project.")
    service_category: ServiceCategory | None = Field(
        default=None, description="Closest service category or out_of_scope or null."
    )
    budget_min: float | None = Field(default=None, ge=0, description="Minimum stated numeric budget.")
    budget_max: float | None = Field(default=None, ge=0, description="Maximum stated numeric budget.")
    currency: CurrencyCode | None = Field(default=None, description="INR, USD, EUR, GBP, or null.")
    timeline_days: int | None = Field(
        default=None, ge=0, le=3650, description="Requested delivery timeline in integer days."
    )
    decision_maker: bool | None = Field(
        default=None, description="True only with explicit owner/founder/approver evidence."
    )
    purchase_intent: IntentLevel | None = Field(default=None)
    urgency: UrgencyLevel | None = Field(default=None)
    language: LanguageCode | None = Field(default="en")
    missing_fields: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    safety_flags: list[SafetyFlag] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=2)
    contradictions: list[str] = Field(default_factory=list)
    is_spam_or_irrelevant: bool = Field(default=False)
    is_student_or_academic: bool = Field(default=False)
    extraction_confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("clarifying_questions")
    @classmethod
    def _cap_questions(cls, v: list[str]) -> list[str]:
        cleaned = [q.strip() for q in v if q and q.strip()]
        return cleaned[:2]

    @field_validator("safety_flags")
    @classmethod
    def _dedup_flags(cls, v: list[SafetyFlag]) -> list[SafetyFlag]:
        return list(dict.fromkeys(v))

    @field_validator("missing_fields")
    @classmethod
    def _dedup_missing(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(x.strip().lower() for x in v if x and x.strip()))

    @model_validator(mode="after")
    def _check_budget_bounds(self) -> QualificationExtraction:
        if self.budget_min is not None and self.budget_max is not None and self.budget_min > self.budget_max:
            raise ValueError("budget_min cannot exceed budget_max")
        if (self.budget_min is not None or self.budget_max is not None) and self.currency is None:
            raise ValueError("currency is required when budget_min or budget_max is provided")
        return self


class ScoringResult(BaseModel):
    """Deterministic hybrid scoring output."""

    score: int = Field(..., ge=0, le=100)
    classification: Literal["HOT", "WARM", "COLD"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    reason: str
    signals: dict[str, int]
    confidence_breakdown: dict[str, float | int | list[str]]
    rubric_version: str = "1.0"
