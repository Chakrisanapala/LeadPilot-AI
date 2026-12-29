"""Relational ORM models for LeadPilot AI (SQLite + PostgreSQL/Supabase portable)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base, utc_now


def new_uuid() -> str:
    return str(uuid.uuid4())


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    primary_source: Mapped[str] = mapped_column(String(32), index=True)
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)

    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    instagram_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    instagram_username: Mapped[str | None] = mapped_column(String(120), nullable=True)

    company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    business_need: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_category: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)

    budget_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    budget_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    timeline_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decision_maker: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    purchase_intent: Mapped[str | None] = mapped_column(String(30), nullable=True)
    urgency: Mapped[str | None] = mapped_column(String(30), nullable=True)
    language: Mapped[str | None] = mapped_column(String(30), nullable=True, default="en")

    extracted_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    safety_flags: Mapped[list[str]] = mapped_column(JSON, default=list)

    score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    classification: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    scoring_signals: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    score_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)
    assigned_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    consent_status: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    opt_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    clarification_cycles: Mapped[int] = mapped_column(Integer, default=0)
    raw_first_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    last_interaction_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )
    next_followup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    identities: Mapped[list[LeadIdentity]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    inbound_events: Mapped[list[InboundEvent]] = relationship(back_populates="lead")
    qualification_results: Mapped[list[QualificationResult]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    score_history: Mapped[list[LeadScore]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    activities: Mapped[list[Activity]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    handovers: Mapped[list[HumanHandover]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    followup_jobs: Mapped[list[FollowupJob]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )
    bookings: Mapped[list[MeetingBooking]] = relationship(
        back_populates="lead", cascade="all, delete-orphan"
    )


class LeadIdentity(Base):
    __tablename__ = "lead_identities"
    __table_args__ = (
        UniqueConstraint("identity_type", "identity_value", name="uq_identity_type_value"),
        Index("ix_lead_identities_lead", "lead_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    identity_type: Mapped[str] = mapped_column(String(40), nullable=False)  # email | phone | instagram_id | instagram_username
    identity_value: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    lead: Mapped[Lead] = relationship(back_populates="identities")


class InboundEvent(Base):
    __tablename__ = "inbound_events"
    __table_args__ = (
        UniqueConstraint("source", "external_event_id", name="uq_source_external_event"),
        Index("ix_inbound_events_trace", "trace_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # instagram | website | reply
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(160), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    normalized_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    processing_status: Mapped[str] = mapped_column(String(32), default="RECEIVED")
    dedup_action: Mapped[str | None] = mapped_column(String(40), nullable=True)  # new_lead | merged | conflict_review | reply_resumed
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped[Lead | None] = relationship(back_populates="inbound_events")


class QualificationResult(Base):
    __tablename__ = "qualification_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    inbound_event_id: Mapped[str | None] = mapped_column(
        ForeignKey("inbound_events.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    missing_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    safety_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    clarifying_questions: Mapped[list[str]] = mapped_column(JSON, default=list)
    contradictions: Mapped[list[str]] = mapped_column(JSON, default=list)
    extraction_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    repair_attempts: Mapped[int] = mapped_column(Integer, default=0)
    validation_status: Mapped[str] = mapped_column(String(30), default="VALID")  # VALID | REPAIRED | FALLBACK
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    lead: Mapped[Lead] = relationship(back_populates="qualification_results")


class LeadScore(Base):
    __tablename__ = "lead_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    classification: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    signals: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    confidence_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(20), default="1.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    lead: Mapped[Lead] = relationship(back_populates="score_history")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(40), default="OPEN", index=True)
    # Persisted workflow state snapshot so replies resume after server restart
    state_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    pending_questions: Mapped[list[str]] = mapped_column(JSON, default=list)
    offered_slots: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    awaiting_type: Mapped[str | None] = mapped_column(String(40), nullable=True)  # clarification | booking_slot | none
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    lead: Mapped[Lead] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # inbound | outbound | system
    sender_type: Mapped[str] = mapped_column(String(24), nullable=False)  # customer | assistant | human | system
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    template_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), default="SIMULATED", index=True)
    # PENDING | SCHEDULED | SIMULATED | SENT | FAILED | CANCELLED | SUPPRESSED
    is_proactive: Mapped[bool] = mapped_column(Boolean, default=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor: Mapped[str] = mapped_column(String(80), default="system")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)

    lead: Mapped[Lead] = relationship(back_populates="activities")


class HumanHandover(Base):
    __tablename__ = "human_handovers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    priority: Mapped[str] = mapped_column(String(16), default="MEDIUM", index=True)  # HIGH | MEDIUM | LOW
    category: Mapped[str] = mapped_column(String(40), nullable=False)  # sensitive | low_confidence | identity_conflict | human_request | model_failure | contradiction
    escalation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_next_action: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)  # OPEN | ACCEPTED | RESOLVED | CLOSED
    assigned_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="handovers")


class FollowupJob(Base):
    __tablename__ = "followup_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_followup_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)  # warm_reminder | clarification_timeout | cold_nurture
    template_name: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="SCHEDULED", index=True)
    # SCHEDULED | DISPATCHED | CANCELLED | SUPPRESSED | FAILED
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="followup_jobs")


class MeetingBooking(Base):
    __tablename__ = "meeting_bookings"
    __table_args__ = (
        # Prevents double-booking the same active slot; cancelled bookings clear active_slot_key to NULL.
        UniqueConstraint("active_slot_key", name="uq_active_meeting_slot"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    booking_reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    slot_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    slot_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Kolkata")
    active_slot_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    platform: Mapped[str] = mapped_column(String(40), default="Google Meet")
    calendar_mode: Mapped[str] = mapped_column(String(32), default="simulated")  # simulated | google_calendar
    meeting_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_event_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="CONFIRMED", index=True)  # PENDING | CONFIRMED | CANCELLED | SIMULATED
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    lead: Mapped[Lead] = relationship(back_populates="bookings")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_node: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    sanitized_input: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    validated_output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    model_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decision: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scoring_signals: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outcome: Mapped[str] = mapped_column(String(32), default="OK")  # OK | WARN | ERROR | BLOCKED | SKIPPED
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class FailedJob(Base):
    __tablename__ = "failed_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inbound_event_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error_category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # llm_timeout | rate_limit | invalid_json | schema_validation | db_write | delivery_failure | calendar_failure | invalid_transition | workflow_error
    failed_step: Mapped[str] = mapped_column(String(60), nullable=False)
    sanitized_error: Mapped[str] = mapped_column(Text, nullable=False)
    payload_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    resolution_status: Mapped[str] = mapped_column(String(24), default="UNRESOLVED", index=True)
    # UNRESOLVED | RECOVERED | IGNORED
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_label: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)  # gemini | mock
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(40), default="v1")
    dataset_size: Mapped[int] = mapped_column(Integer, nullable=False)
    is_live_llm: Mapped[bool] = mapped_column(Boolean, default=False)
    summary_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    results_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class HumanFeedback(Base):
    __tablename__ = "human_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    handover_id: Mapped[str | None] = mapped_column(
        ForeignKey("human_handovers.id", ondelete="SET NULL"), nullable=True
    )
    reviewer: Mapped[str] = mapped_column(String(120), default="Sales Reviewer")
    original_classification: Mapped[str | None] = mapped_column(String(16), nullable=True)
    corrected_classification: Mapped[str | None] = mapped_column(String(16), nullable=True)
    original_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    corrected_fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_handover: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    disagreement: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
