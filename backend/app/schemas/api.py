"""API response and mutation schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class WorkflowStepTrace(BaseModel):
    node: str
    status: str  # OK | SKIPPED | WARN | ERROR | BLOCKED
    duration_ms: float
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class IngestResponse(BaseModel):
    trace_id: str
    idempotent_replay: bool = False
    dedup_action: str
    lead_id: str | None
    inbound_event_id: str
    status: str
    score: int | None = None
    classification: str | None = None
    confidence: float | None = None
    route: str
    provider: str
    model_name: str
    prompt_version: str
    is_live_llm: bool
    reason: str
    signals: dict[str, int] = Field(default_factory=dict)
    extracted: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    safety_flags: list[str] = Field(default_factory=list)
    generated_message: str | None = None
    delivery_status: str | None = None
    normalized_record: dict[str, Any] = Field(default_factory=dict)
    booking_reference: str | None = None
    handover_id: str | None = None
    duration_ms: float
    steps: list[WorkflowStepTrace] = Field(default_factory=list)


class HandoverActionRequest(BaseModel):
    action: Literal["accept", "resolve", "close", "assign", "update"]
    reviewer: str = Field(default="Sales Reviewer", max_length=120)
    assigned_owner: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    override_classification: Literal["HOT", "WARM", "COLD"] | None = None
    override_reason: str | None = Field(default=None, max_length=1000)
    corrected_fields: dict[str, Any] = Field(default_factory=dict)


class LeadUpdateRequest(BaseModel):
    assigned_owner: str | None = None
    status: str | None = None
    override_classification: Literal["HOT", "WARM", "COLD"] | None = None
    override_reason: str | None = None
    reviewer: str = "Sales Reviewer"
    notes: str | None = None


class SettingsUpdateRequest(BaseModel):
    score_hot_threshold: int | None = Field(default=None, ge=50, le=95)
    score_warm_threshold: int | None = Field(default=None, ge=15, le=74)
    confidence_low_threshold: float | None = Field(default=None, ge=0.2, le=0.95)
    max_proactive_followups_per_7_days: int | None = Field(default=None, ge=1, le=10)
    min_followup_interval_hours: int | None = Field(default=None, ge=1, le=168)
    max_clarification_questions: int | None = Field(default=None, ge=1, le=3)
    clarification_timeout_hours: int | None = Field(default=None, ge=1, le=168)
    active_prompt_version: Literal["v1", "v2"] | None = None


class BookingActionRequest(BaseModel):
    action: Literal["cancel"]
    reason: str | None = None


class AdvanceClockRequest(BaseModel):
    hours: float = Field(default=25.0, ge=0.1, le=720.0)


class MessageOut(BaseModel):
    id: str
    direction: str
    sender_type: str
    channel: str
    template_name: str | None
    body: str
    delivery_status: str
    is_proactive: bool
    meta: dict[str, Any]
    created_at: datetime


class ActivityOut(BaseModel):
    id: str
    activity_type: str
    summary: str
    from_status: str | None
    to_status: str | None
    actor: str
    details: dict[str, Any]
    trace_id: str | None
    created_at: datetime
