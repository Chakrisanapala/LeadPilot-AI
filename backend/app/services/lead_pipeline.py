"""High-level orchestration service for ingestion, idempotency, replies, and booking."""

from __future__ import annotations

import re
import time
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.base import BaseLLMProvider
from app.agents.qualifier import build_llm_provider
from app.core.config import Settings, get_settings
from app.core.logging import correlation_id_var, get_logger
from app.database.models import (
    Conversation,
    InboundEvent,
    Lead,
    Message,
)
from app.database.session import utc_now
from app.guardrails.safety import inspect_inbound_safety
from app.integrations.calendar import (
    BaseCalendarAdapter,
    CalendarAdapterError,
    CalendarConflictError,
    CalendarSlot,
    build_calendar_adapter,
)
from app.integrations.delivery import SimulatedDeliveryAdapter
from app.schemas.api import IngestResponse, WorkflowStepTrace
from app.schemas.lead import (
    CustomerReplyPayload,
    InstagramWebhookPayload,
    NormalizedLeadInput,
    WebsiteLeadPayload,
)
from app.services.audit import enqueue_failed_job, record_activity, record_audit_log
from app.services.normalization import (
    build_reply_event_id,
    normalize_instagram_payload,
    normalize_website_payload,
)
from app.services.observability import emit_trace_event
from app.services.settings_service import get_effective_runtime_policy
from app.services.templates import (
    render_booking_confirmation_message,
    render_slot_unavailable_message,
)
from app.workflows.graph import (
    LeadWorkflowState,
    _cancel_pending_followups,
    _dispatch_message,
    _safe_transition,
    compile_lead_workflow,
)

logger = get_logger(__name__)


class LeadNotFoundError(LookupError):
    """Raised when a referenced lead does not exist."""


def _register_inbound_event(
    db: Session,
    *,
    source: str,
    event_type: str,
    external_event_id: str,
    payload_hash: str,
    raw_payload: dict[str, Any],
    normalized_payload: dict[str, Any],
    trace_id: str,
) -> tuple[InboundEvent, bool]:
    """Atomically inserts an InboundEvent or detects an exact idempotent replay.

    Returns `(event, is_replay)`.
    """
    existing = db.scalar(
        select(InboundEvent).where(
            InboundEvent.source == source,
            InboundEvent.external_event_id == external_event_id,
        )
    )
    if existing is not None:
        return existing, True

    row = InboundEvent(
        source=source,
        event_type=event_type,
        external_event_id=external_event_id,
        payload_hash=payload_hash,
        raw_payload=raw_payload,
        normalized_payload=normalized_payload,
        processing_status="RECEIVED",
        trace_id=trace_id,
    )
    db.add(row)
    try:
        db.flush()
        db.commit()
        return row, False
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(InboundEvent).where(
                InboundEvent.source == source,
                InboundEvent.external_event_id == external_event_id,
            )
        )
        if existing is not None:
            return existing, True
        raise


def _idempotent_response(db: Session, event: InboundEvent, trace_id: str, start: float) -> IngestResponse:
    lead = db.get(Lead, event.lead_id) if event.lead_id else None
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return IngestResponse(
        trace_id=trace_id,
        idempotent_replay=True,
        dedup_action="idempotent_replay",
        lead_id=lead.id if lead else event.lead_id,
        inbound_event_id=event.id,
        status=lead.status if lead else event.processing_status,
        score=lead.score if lead else None,
        classification=lead.classification if lead else None,
        confidence=lead.confidence if lead else None,
        route="DUPLICATE_EVENT",
        provider="idempotency-guard",
        model_name="db-unique-constraint",
        prompt_version="n/a",
        is_live_llm=False,
        reason=(
            f"Event ({event.source}, {event.external_event_id}) was already processed "
            f"(original trace {event.trace_id[:8]}). No duplicate lead or follow-up created."
        ),
        signals=lead.scoring_signals if lead else {},
        extracted=lead.extracted_data if lead else {},
        missing_fields=lead.missing_fields if lead else [],
        safety_flags=lead.safety_flags if lead else [],
        normalized_record=event.normalized_payload,
        duration_ms=elapsed,
        steps=[
            WorkflowStepTrace(
                node="IdempotencyCheck",
                status="SKIPPED",
                duration_ms=elapsed,
                summary="Replayed webhook ignored safely via UNIQUE(source, external_event_id).",
                details={"original_event_id": event.id, "original_trace_id": event.trace_id},
            )
        ],
    )


def process_normalized_lead(
    db: Session,
    normalized: NormalizedLeadInput,
    *,
    settings: Settings | None = None,
    llm_provider: BaseLLMProvider | None = None,
    delivery_adapter: SimulatedDeliveryAdapter | None = None,
    calendar_adapter: BaseCalendarAdapter | None = None,
    prompt_version_override: str | None = None,
    existing_lead_id: str | None = None,
    conversation_context: str = "None",
    is_synthetic_demo: bool = False,
) -> IngestResponse:
    cfg = settings or get_settings()
    provider = llm_provider or build_llm_provider(cfg)
    delivery = delivery_adapter or SimulatedDeliveryAdapter()
    calendar = calendar_adapter or build_calendar_adapter(cfg)

    trace_id = uuid.uuid4().hex
    correlation_id_var.set(trace_id)
    t_start = time.perf_counter()

    event_row, is_replay = _register_inbound_event(
        db,
        source=normalized.source,
        event_type=normalized.event_type,
        external_event_id=normalized.external_event_id,
        payload_hash=normalized.payload_hash,
        raw_payload=normalized.raw_payload,
        normalized_payload=normalized.model_dump(mode="json"),
        trace_id=trace_id,
    )
    if is_replay:
        return _idempotent_response(db, event_row, trace_id, t_start)

    policy = get_effective_runtime_policy(db)
    prompt_version = prompt_version_override or str(policy.get("active_prompt_version", cfg.active_prompt_version))

    app_graph = compile_lead_workflow(
        db,
        settings=cfg,
        llm_provider=provider,
        delivery_adapter=delivery,
        calendar_adapter=calendar,
    )

    init_state: LeadWorkflowState = {
        "trace_id": trace_id,
        "normalized": normalized,
        "inbound_event_id": event_row.id,
        "is_reply": existing_lead_id is not None,
        "is_synthetic_demo": is_synthetic_demo,
        "existing_lead_id": existing_lead_id,
        "conversation_context": conversation_context,
        "prompt_version": prompt_version,
        "policy": policy,
        "steps": [],
    }

    try:
        final_state: LeadWorkflowState = app_graph.invoke(init_state)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Workflow execution error", extra={"extra_data": {"error": str(exc)[:300]}})
        # Best-effort error queue write on fresh transaction
        try:
            enqueue_failed_job(
                db,
                trace_id=trace_id,
                inbound_event_id=event_row.id,
                error_category="db_write" if "sqlite" in str(exc).lower() or "database" in str(exc).lower() else "workflow_error",
                failed_step="workflow_commit",
                error_message=str(exc),
                idempotency_key=f"commit_fail:{event_row.id}",
            )
            db.commit()
        except Exception:
            db.rollback()
        raise

    lead = db.get(Lead, final_state["lead_id"]) if final_state.get("lead_id") else None
    qual = final_state.get("qualification")
    scoring = final_state.get("scoring")
    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    emit_trace_event(
        trace_id=trace_id,
        name="lead_workflow_completed",
        metadata={
            "source": normalized.source,
            "route": final_state.get("route"),
            "score": scoring.score if scoring else None,
            "classification": scoring.classification if scoring else None,
            "provider": qual.provider if qual else "deterministic",
            "duration_ms": elapsed_ms,
        },
    )

    return IngestResponse(
        trace_id=trace_id,
        idempotent_replay=False,
        dedup_action=final_state.get("dedup_action", "new_lead"),
        lead_id=lead.id if lead else None,
        inbound_event_id=event_row.id,
        status=lead.status if lead else "FAILED",
        score=scoring.score if scoring else (lead.score if lead else None),
        classification=scoring.classification if scoring else (lead.classification if lead else None),
        confidence=scoring.confidence if scoring else (lead.confidence if lead else None),
        route=final_state.get("route", "FAILED"),
        provider=qual.provider if qual else "deterministic-safety",
        model_name=qual.model_name if qual else "policy-engine-v1",
        prompt_version=qual.prompt_version if qual else "n/a",
        is_live_llm=bool(qual.is_live_llm) if qual else False,
        reason=final_state.get("route_reason") or (scoring.reason if scoring else ""),
        signals=scoring.signals if scoring else (lead.scoring_signals if lead else {}),
        extracted=lead.extracted_data if lead else {},
        missing_fields=final_state.get("missing_fields", lead.missing_fields if lead else []),
        safety_flags=final_state["safety"].flags if "safety" in final_state else [],
        generated_message=final_state.get("generated_message"),
        delivery_status=final_state.get("delivery_status"),
        normalized_record=normalized.model_dump(mode="json"),
        handover_id=final_state.get("handover_id"),
        duration_ms=elapsed_ms,
        steps=[WorkflowStepTrace(**s) for s in final_state.get("steps") or []],
    )


def ingest_instagram_lead(
    db: Session,
    payload: InstagramWebhookPayload,
    **kwargs: Any,
) -> IngestResponse:
    normalized = normalize_instagram_payload(payload)
    return process_normalized_lead(db, normalized, **kwargs)


def ingest_website_lead(
    db: Session,
    payload: WebsiteLeadPayload,
    **kwargs: Any,
) -> IngestResponse:
    normalized = normalize_website_payload(payload)
    return process_normalized_lead(db, normalized, **kwargs)


def _match_offered_slot(reply_text: str, offered_slots: list[dict[str, Any]]) -> CalendarSlot | None:
    if not offered_slots:
        return None
    t = reply_text.strip().lower()
    chosen: dict[str, Any] | None = None

    # Exact option number ("1", "option 2", "slot 3", "#1", "1st")
    m = re.search(r"\b(?:option|slot|#)?\s*([1-9])(?:st|nd|rd|th)?\b", t)
    if m:
        idx = int(m.group(1))
        chosen = next((s for s in offered_slots if s.get("index") == idx), None)

    if chosen is None:
        ordinals = {"first": 1, "second": 2, "third": 3, "one": 1, "two": 2, "three": 3}
        for word, idx in ordinals.items():
            if re.search(rf"\b{word}\b", t):
                chosen = next((s for s in offered_slots if s.get("index") == idx), None)
                if chosen:
                    break

    if chosen is None:
        for slot in offered_slots:
            label = str(slot.get("label", "")).lower()
            # Match date token like "30 dec" or time like "11:00" or "3:00" or "15:00"
            if any(part in t for part in [label[:10], label[-8:].strip().lstrip("0")]):
                chosen = slot
                break

    if chosen is None:
        return None

    return CalendarSlot(
        index=int(chosen["index"]),
        start_utc=datetime.fromisoformat(chosen["start_utc"]),
        end_utc=datetime.fromisoformat(chosen["end_utc"]),
        timezone=str(chosen["timezone"]),
        label=str(chosen["label"]),
        slot_key=str(chosen["slot_key"]),
    )


def handle_customer_reply(
    db: Session,
    lead_id: str,
    payload: CustomerReplyPayload,
    *,
    settings: Settings | None = None,
    llm_provider: BaseLLMProvider | None = None,
    delivery_adapter: SimulatedDeliveryAdapter | None = None,
    calendar_adapter: BaseCalendarAdapter | None = None,
) -> IngestResponse:
    """Resumes an existing lead's conversation after a customer reply (restart-safe)."""
    cfg = settings or get_settings()
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise LeadNotFoundError(f"Lead {lead_id} not found.")

    delivery = delivery_adapter or SimulatedDeliveryAdapter()
    calendar = calendar_adapter or build_calendar_adapter(cfg)
    policy = get_effective_runtime_policy(db)

    conv = db.scalar(
        select(Conversation).where(Conversation.lead_id == lead.id).order_by(Conversation.updated_at.desc())
    )
    if conv is None:
        conv = Conversation(lead_id=lead.id, channel=payload.channel or lead.primary_source, state="OPEN", state_snapshot={})
        db.add(conv)
        db.flush()

    channel = payload.channel or conv.channel or lead.primary_source

    # Safety check runs BEFORE booking slot matching so opt-out/complaints always win
    safety = inspect_inbound_safety(payload.message)

    # Check if this reply is answering a consultation slot offer
    if conv.awaiting_type == "booking_slot" and not safety.is_opt_out and not safety.requires_human_escalation and not lead.opted_out:
        t0 = time.perf_counter()
        trace_id = uuid.uuid4().hex
        ext_event_id, payload_hash = build_reply_event_id(lead.id, payload)
        event_row, is_replay = _register_inbound_event(
            db,
            source=channel,
            event_type="reply",
            external_event_id=ext_event_id,
            payload_hash=payload_hash,
            raw_payload=payload.model_dump(mode="json"),
            normalized_payload={"lead_id": lead.id, "message": payload.message},
            trace_id=trace_id,
        )
        if is_replay:
            return _idempotent_response(db, event_row, trace_id, t0)
        event_row.lead_id = lead.id
        event_row.dedup_action = "reply_booking"

        db.add(
            Message(
                conversation_id=conv.id,
                lead_id=lead.id,
                direction="inbound",
                sender_type="customer",
                channel=channel,
                body=payload.message.strip(),
                delivery_status="SENT",
                is_proactive=False,
                idempotency_key=f"in:{event_row.id}",
            )
        )
        matched_slot = _match_offered_slot(payload.message, list(conv.offered_slots or []))
        if matched_slot is not None:
            try:
                booking = calendar.reserve_slot(
                    db,
                    lead_id=lead.id,
                    slot=matched_slot,
                    platform="Google Meet",
                )
                confirm_body = render_booking_confirmation_message(
                    name=lead.name,
                    business_need=lead.business_need,
                    service_category=lead.service_category,
                    slot_label=matched_slot.label,
                    timezone=matched_slot.timezone,
                    platform=booking.platform,
                    booking_reference=booking.booking_reference,
                    meeting_link=booking.meeting_link,
                    calendar_mode=booking.calendar_mode,
                )
                conv.awaiting_type = "none"
                conv.offered_slots = []
                lead.next_followup_at = None
                _cancel_pending_followups(db, lead.id, "Meeting booked.")
                deliv = _dispatch_message(
                    db,
                    lead=lead,
                    conversation=conv,
                    delivery_adapter=delivery,
                    template_name="booking_confirmation",
                    body=confirm_body,
                    is_proactive=False,
                    policy=policy,
                    trace_id=trace_id,
                    idempotency_key=f"out:{event_row.id}:booking_confirm",
                    meta={"booking_reference": booking.booking_reference, "calendar_mode": booking.calendar_mode},
                )
                _safe_transition(
                    db,
                    lead,
                    "MEETING_BOOKED",
                    trace_id,
                    reason=f"Consultation booked ({booking.booking_reference}) for {matched_slot.label}.",
                )
                event_row.processing_status = "PROCESSED"
                event_row.processed_at = utc_now()
                record_audit_log(
                    db,
                    trace_id=trace_id,
                    lead_id=lead.id,
                    workflow_node="ConfirmBooking",
                    action="reserve_slot",
                    sanitized_input={"message": payload.message[:200]},
                    validated_output={"booking_reference": booking.booking_reference, "slot": matched_slot.label},
                    model_identifier="deterministic:calendar-service",
                    decision="MEETING_BOOKED",
                    outcome="OK",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
                db.commit()
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                return IngestResponse(
                    trace_id=trace_id,
                    dedup_action="reply_booking",
                    lead_id=lead.id,
                    inbound_event_id=event_row.id,
                    status=lead.status,
                    score=lead.score,
                    classification=lead.classification,
                    confidence=lead.confidence,
                    route="MEETING_BOOKED",
                    provider="deterministic-calendar",
                    model_name=calendar.mode,
                    prompt_version="n/a",
                    is_live_llm=False,
                    reason=f"Confirmed {calendar.mode} booking {booking.booking_reference} for {matched_slot.label}.",
                    signals=lead.scoring_signals,
                    extracted=lead.extracted_data,
                    generated_message=confirm_body,
                    delivery_status=deliv,
                    booking_reference=booking.booking_reference,
                    duration_ms=elapsed,
                    steps=[
                        WorkflowStepTrace(
                            node="MatchSlotAndReserve",
                            status="OK",
                            duration_ms=elapsed,
                            summary=f"Reserved {matched_slot.label} ({booking.booking_reference}).",
                        )
                    ],
                )
            except (CalendarConflictError, CalendarAdapterError) as exc:
                new_slots = calendar.get_available_slots(db, timezone_name=cfg.default_timezone, count=3)
                conv.offered_slots = [
                    {
                        "index": s.index,
                        "start_utc": s.start_utc.isoformat(),
                        "end_utc": s.end_utc.isoformat(),
                        "timezone": s.timezone,
                        "label": s.label,
                        "slot_key": s.slot_key,
                    }
                    for s in new_slots
                ]
                retry_body = render_slot_unavailable_message(
                    name=lead.name, slots=new_slots, timezone=cfg.default_timezone
                )
                deliv = _dispatch_message(
                    db,
                    lead=lead,
                    conversation=conv,
                    delivery_adapter=delivery,
                    template_name="booking_slot_unavailable",
                    body=retry_body,
                    is_proactive=False,
                    policy=policy,
                    trace_id=trace_id,
                    idempotency_key=f"out:{event_row.id}:slot_unavailable",
                )
                record_activity(
                    db,
                    lead_id=lead.id,
                    activity_type="booking_conflict",
                    summary=f"Requested slot unavailable: {exc}. Offered fresh open slots.",
                    trace_id=trace_id,
                )
                db.commit()
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                return IngestResponse(
                    trace_id=trace_id,
                    dedup_action="reply_booking_conflict",
                    lead_id=lead.id,
                    inbound_event_id=event_row.id,
                    status=lead.status,
                    score=lead.score,
                    classification=lead.classification,
                    confidence=lead.confidence,
                    route="BOOKING_SLOT_UNAVAILABLE",
                    provider="deterministic-calendar",
                    model_name=calendar.mode,
                    prompt_version="n/a",
                    is_live_llm=False,
                    reason=str(exc),
                    signals=lead.scoring_signals,
                    generated_message=retry_body,
                    delivery_status=deliv,
                    duration_ms=elapsed,
                    steps=[
                        WorkflowStepTrace(
                            node="MatchSlotAndReserve",
                            status="WARN",
                            duration_ms=elapsed,
                            summary=str(exc),
                        )
                    ],
                )
        else:
            # Did not match an option number -> check if user is providing new business info vs ambiguous slot
            if any(k in payload.message.lower() for k in ["slot", "time", "option", "tomorrow", "am", "pm", "book", "monday", "tuesday", "wednesday", "thursday", "friday"]):
                new_slots = calendar.get_available_slots(db, timezone_name=cfg.default_timezone, count=3)
                conv.offered_slots = [
                    {
                        "index": s.index,
                        "start_utc": s.start_utc.isoformat(),
                        "end_utc": s.end_utc.isoformat(),
                        "timezone": s.timezone,
                        "label": s.label,
                        "slot_key": s.slot_key,
                    }
                    for s in new_slots
                ]
                body = render_slot_unavailable_message(
                    name=lead.name, slots=new_slots, timezone=cfg.default_timezone
                )
                deliv = _dispatch_message(
                    db,
                    lead=lead,
                    conversation=conv,
                    delivery_adapter=delivery,
                    template_name="booking_slot_unavailable",
                    body=body,
                    is_proactive=False,
                    policy=policy,
                    trace_id=trace_id,
                    idempotency_key=f"out:{event_row.id}:slot_clarify",
                )
                db.commit()
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                return IngestResponse(
                    trace_id=trace_id,
                    dedup_action="reply_booking_retry",
                    lead_id=lead.id,
                    inbound_event_id=event_row.id,
                    status=lead.status,
                    score=lead.score,
                    classification=lead.classification,
                    confidence=lead.confidence,
                    route="BOOKING_SLOT_CLARIFY",
                    provider="deterministic-calendar",
                    model_name=calendar.mode,
                    prompt_version="n/a",
                    is_live_llm=False,
                    reason="Could not match requested slot; re-sent available options.",
                    signals=lead.scoring_signals,
                    generated_message=body,
                    delivery_status=deliv,
                    duration_ms=elapsed,
                )
            # Otherwise fall through to normal workflow re-qualification!
            db.commit()

    # Cancel any pending clarification timeout since the customer replied!
    _cancel_pending_followups(db, lead.id, "Customer replied before timeout.")
    conv.awaiting_type = "none"

    prior_facts = (
        f"Known lead facts: name={lead.name}, company={lead.company}, service={lead.service_category}, "
        f"budget_min={lead.budget_min}, budget_max={lead.budget_max}, currency={lead.currency}, "
        f"timeline_days={lead.timeline_days}, decision_maker={lead.decision_maker}. "
        f"First message: {(lead.raw_first_message or '')[:300]}"
    )

    ext_event_id, payload_hash = build_reply_event_id(lead.id, payload)
    normalized = NormalizedLeadInput(
        source="instagram" if channel == "instagram" else "website",
        event_type="reply",
        external_event_id=ext_event_id,
        payload_hash=payload_hash,
        sender_name=lead.name,
        email=lead.email,
        phone=lead.phone,
        instagram_id=lead.instagram_id,
        instagram_username=lead.instagram_username,
        company=lead.company,
        location=lead.location,
        message=payload.message.strip(),
        contact_consent=lead.consent_status,
        event_timestamp=payload.timestamp or utc_now(),
        raw_payload=payload.model_dump(mode="json"),
    )
    return process_normalized_lead(
        db,
        normalized,
        settings=cfg,
        llm_provider=llm_provider,
        delivery_adapter=delivery,
        calendar_adapter=calendar,
        existing_lead_id=lead.id,
        conversation_context=prior_facts,
    )
