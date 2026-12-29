"""CRM, Overview dashboard, Conversations, Reviews, Meetings, Logs, Demo, and Evaluation routes."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import require_admin_access
from app.database.models import (
    Activity,
    AuditLog,
    Conversation,
    FollowupJob,
    HumanFeedback,
    HumanHandover,
    InboundEvent,
    Lead,
    MeetingBooking,
    Message,
    QualificationResult,
)
from app.database.session import ensure_utc, get_db, utc_now
from app.integrations.calendar import build_calendar_adapter
from app.schemas.api import BookingActionRequest, HandoverActionRequest, LeadUpdateRequest
from app.schemas.lead import InstagramWebhookPayload, WebsiteLeadPayload
from app.services.audit import record_activity, record_audit_log
from app.services.lead_pipeline import ingest_instagram_lead, ingest_website_lead
from app.utils.masking import sanitize_for_log
from app.workflows.state_machine import InvalidStateTransitionError, assert_valid_transition

router = APIRouter()


def _csv_safe(value: Any) -> str:
    """Prevents CSV formula injection in spreadsheet tools."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _lead_summary_dict(lead: Lead) -> dict[str, Any]:
    return {
        "id": lead.id,
        "name": lead.name,
        "company": lead.company,
        "primary_source": lead.primary_source,
        "sources": lead.sources or [lead.primary_source],
        "email": lead.email,
        "phone": lead.phone,
        "instagram_username": lead.instagram_username,
        "service_category": lead.service_category,
        "business_need": lead.business_need,
        "budget_min": lead.budget_min,
        "budget_max": lead.budget_max,
        "currency": lead.currency,
        "timeline_days": lead.timeline_days,
        "decision_maker": lead.decision_maker,
        "score": lead.score,
        "classification": lead.classification,
        "confidence": lead.confidence,
        "status": lead.status,
        "assigned_owner": lead.assigned_owner,
        "consent_status": lead.consent_status,
        "opted_out": lead.opted_out,
        "safety_flags": lead.safety_flags or [],
        "is_synthetic_demo": lead.is_synthetic_demo,
        "created_at": lead.created_at,
        "updated_at": lead.updated_at,
        "last_interaction_at": lead.last_interaction_at,
        "next_followup_at": lead.next_followup_at,
    }


@router.get("/overview")
def get_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    leads = list(db.scalars(select(Lead)).all())
    total_leads = len(leads)
    class_counts = Counter(l.classification or "UNSCORED" for l in leads)
    source_counts = Counter()
    for l in leads:
        for s in (l.sources or [l.primary_source]):
            source_counts[s] += 1

    pending_reviews = db.scalar(
        select(func.count(HumanHandover.id)).where(HumanHandover.status.in_(["OPEN", "ACCEPTED"]))
    ) or 0
    meetings_booked = db.scalar(
        select(func.count(MeetingBooking.id)).where(MeetingBooking.status.in_(["CONFIRMED", "SIMULATED"]))
    ) or 0
    followups_scheduled = db.scalar(
        select(func.count(FollowupJob.id)).where(FollowupJob.status == "SCHEDULED")
    ) or 0
    merged_events = db.scalar(
        select(func.count(InboundEvent.id)).where(InboundEvent.dedup_action == "merged")
    ) or 0
    opted_out_count = sum(1 for l in leads if l.opted_out)

    # Average qualification time from real QualificationResult rows (or AuditLog fallback)
    avg_qual_ms = db.scalar(select(func.avg(AuditLog.duration_ms)).where(AuditLog.workflow_node == "RecordAuditEvent"))
    if avg_qual_ms is None:
        avg_qual_ms = 0.0

    # Daily activity trend (last 7 UTC dates)
    today = utc_now().date()
    day_buckets: dict[str, int] = {(today - timedelta(days=i)).isoformat(): 0 for i in range(6, -1, -1)}
    for l in leads:
        d = (ensure_utc(l.created_at) or utc_now()).date().isoformat()
        if d in day_buckets:
            day_buckets[d] += 1

    # Qualification funnel
    total_events = db.scalar(select(func.count(InboundEvent.id))) or 0
    scored_count = sum(1 for l in leads if l.classification is not None)
    hot_count = class_counts.get("HOT", 0)
    funnel = [
        {"stage": "Events Captured", "count": total_events},
        {"stage": "Unique Leads", "count": total_leads},
        {"stage": "Scored", "count": scored_count},
        {"stage": "Hot Qualified", "count": hot_count},
        {"stage": "Meetings Booked", "count": meetings_booked},
    ]

    recent_leads = list(db.scalars(select(Lead).order_by(Lead.last_interaction_at.desc()).limit(6)).all())
    priority_reviews = list(
        db.scalars(
            select(HumanHandover)
            .where(HumanHandover.status.in_(["OPEN", "ACCEPTED"]))
            .order_by(HumanHandover.created_at.desc())
            .limit(5)
        ).all()
    )
    recent_activities = list(
        db.scalars(select(Activity).order_by(Activity.created_at.desc()).limit(8)).all()
    )

    return {
        "metrics": {
            "total_leads": total_leads,
            "hot_leads": class_counts.get("HOT", 0),
            "warm_leads": class_counts.get("WARM", 0),
            "cold_leads": class_counts.get("COLD", 0),
            "pending_reviews": pending_reviews,
            "meetings_booked": meetings_booked,
            "followups_scheduled": followups_scheduled,
            "duplicates_prevented": merged_events,
            "avg_qualification_ms": round(float(avg_qual_ms), 1),
            "opted_out_leads": opted_out_count,
        },
        "distribution": [
            {"name": "HOT", "value": class_counts.get("HOT", 0)},
            {"name": "WARM", "value": class_counts.get("WARM", 0)},
            {"name": "COLD", "value": class_counts.get("COLD", 0)},
        ],
        "by_source": [{"name": k.title(), "value": v} for k, v in source_counts.items()],
        "activity_over_time": [{"date": k[5:], "leads": v} for k, v in day_buckets.items()],
        "funnel": funnel,
        "recent_leads": [_lead_summary_dict(l) for l in recent_leads],
        "priority_reviews": [
            {
                "id": h.id,
                "lead_id": h.lead_id,
                "priority": h.priority,
                "category": h.category,
                "escalation_reason": h.escalation_reason,
                "status": h.status,
                "created_at": h.created_at,
            }
            for h in priority_reviews
        ],
        "recent_activity": [
            {
                "id": a.id,
                "lead_id": a.lead_id,
                "activity_type": a.activity_type,
                "summary": a.summary,
                "created_at": a.created_at,
            }
            for a in recent_activities
        ],
    }


def _apply_lead_filters(
    stmt: Any,
    *,
    q: str | None = None,
    source: str | None = None,
    classification: str | None = None,
    status: str | None = None,
    min_confidence: float | None = None,
    max_confidence: float | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> Any:
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Lead.name.ilike(like),
                Lead.company.ilike(like),
                Lead.email.ilike(like),
                Lead.business_need.ilike(like),
                Lead.service_category.ilike(like),
                Lead.instagram_username.ilike(like),
            )
        )
    if source:
        stmt = stmt.where(Lead.primary_source == source.lower())
    if classification:
        stmt = stmt.where(Lead.classification == classification.upper())
    if status:
        stmt = stmt.where(Lead.status == status.upper())
    if min_confidence is not None:
        stmt = stmt.where(Lead.confidence >= min_confidence)
    if max_confidence is not None:
        stmt = stmt.where(Lead.confidence <= max_confidence)
    if date_from:
        try:
            stmt = stmt.where(Lead.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            stmt = stmt.where(Lead.created_at <= datetime.fromisoformat(date_to) + timedelta(days=1))
        except ValueError:
            pass
    return stmt


@router.get("/leads")
def list_leads(
    q: str | None = Query(default=None),
    source: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    status: str | None = Query(default=None),
    min_confidence: float | None = Query(default=None, ge=0, le=1),
    max_confidence: float | None = Query(default=None, ge=0, le=1),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    sort_by: str = Query(default="last_interaction_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = _apply_lead_filters(
        select(Lead),
        q=q,
        source=source,
        classification=classification,
        status=status,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        date_from=date_from,
        date_to=date_to,
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    sort_columns = {
        "name": Lead.name,
        "company": Lead.company,
        "score": Lead.score,
        "confidence": Lead.confidence,
        "status": Lead.status,
        "created_at": Lead.created_at,
        "last_interaction_at": Lead.last_interaction_at,
    }
    col = sort_columns.get(sort_by, Lead.last_interaction_at)
    order_fn = asc if sort_dir.lower() == "asc" else desc
    rows = list(db.scalars(stmt.order_by(order_fn(col)).offset((page - 1) * page_size).limit(page_size)).all())

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_lead_summary_dict(l) for l in rows],
    }


@router.get("/leads/export.csv")
def export_leads_csv(
    q: str | None = Query(default=None),
    source: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    stmt = _apply_lead_filters(select(Lead), q=q, source=source, classification=classification, status=status)
    rows = list(db.scalars(stmt.order_by(desc(Lead.score))).all())

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID", "Name", "Company", "Sources", "Service", "Score", "Classification",
            "Confidence", "Status", "Owner", "Opted Out", "Budget Min", "Budget Max",
            "Currency", "Timeline Days", "Created At",
        ]
    )
    for l in rows:
        writer.writerow(
            [
                _csv_safe(l.id),
                _csv_safe(l.name),
                _csv_safe(l.company),
                _csv_safe(",".join(l.sources or [l.primary_source])),
                _csv_safe(l.service_category),
                l.score,
                _csv_safe(l.classification),
                l.confidence,
                _csv_safe(l.status),
                _csv_safe(l.assigned_owner),
                l.opted_out,
                l.budget_min,
                l.budget_max,
                _csv_safe(l.currency),
                l.timeline_days,
                l.created_at.isoformat() if l.created_at else "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leadpilot_leads.csv"'},
    )


@router.get("/leads/{lead_id}")
def get_lead_detail(lead_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")

    messages = list(db.scalars(select(Message).where(Message.lead_id == lead.id).order_by(Message.created_at.asc())).all())
    activities = list(db.scalars(select(Activity).where(Activity.lead_id == lead.id).order_by(Activity.created_at.desc())).all())
    handovers = list(db.scalars(select(HumanHandover).where(HumanHandover.lead_id == lead.id).order_by(HumanHandover.created_at.desc())).all())
    bookings = list(db.scalars(select(MeetingBooking).where(MeetingBooking.lead_id == lead.id).order_by(MeetingBooking.slot_start_utc.desc())).all())
    followups = list(db.scalars(select(FollowupJob).where(FollowupJob.lead_id == lead.id).order_by(FollowupJob.scheduled_for.desc())).all())
    quals = list(db.scalars(select(QualificationResult).where(QualificationResult.lead_id == lead.id).order_by(QualificationResult.created_at.desc())).all())
    audits = list(db.scalars(select(AuditLog).where(AuditLog.lead_id == lead.id).order_by(AuditLog.created_at.desc()).limit(30)).all())
    conv = db.scalar(select(Conversation).where(Conversation.lead_id == lead.id).order_by(Conversation.updated_at.desc()))

    return {
        **_lead_summary_dict(lead),
        "location": lead.location,
        "instagram_id": lead.instagram_id,
        "purchase_intent": lead.purchase_intent,
        "urgency": lead.urgency,
        "language": lead.language,
        "raw_first_message": lead.raw_first_message,
        "extracted_data": lead.extracted_data,
        "missing_fields": lead.missing_fields or [],
        "evidence": lead.evidence or [],
        "scoring_signals": lead.scoring_signals or {},
        "score_reason": lead.score_reason,
        "confidence_breakdown": lead.confidence_breakdown or {},
        "conversation_state": {
            "id": conv.id,
            "awaiting_type": conv.awaiting_type,
            "pending_questions": conv.pending_questions or [],
            "offered_slots": conv.offered_slots or [],
        }
        if conv
        else None,
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "sender_type": m.sender_type,
                "channel": m.channel,
                "template_name": m.template_name,
                "body": m.body,
                "delivery_status": m.delivery_status,
                "is_proactive": m.is_proactive,
                "meta": m.meta,
                "created_at": m.created_at,
            }
            for m in messages
        ],
        "activities": [
            {
                "id": a.id,
                "activity_type": a.activity_type,
                "summary": a.summary,
                "from_status": a.from_status,
                "to_status": a.to_status,
                "actor": a.actor,
                "details": a.details,
                "trace_id": a.trace_id,
                "created_at": a.created_at,
            }
            for a in activities
        ],
        "handovers": [
            {
                "id": h.id,
                "priority": h.priority,
                "category": h.category,
                "escalation_reason": h.escalation_reason,
                "recommended_next_action": h.recommended_next_action,
                "status": h.status,
                "assigned_owner": h.assigned_owner,
                "resolution_notes": h.resolution_notes,
                "created_at": h.created_at,
            }
            for h in handovers
        ],
        "bookings": [
            {
                "id": b.id,
                "booking_reference": b.booking_reference,
                "slot_start_utc": b.slot_start_utc,
                "slot_end_utc": b.slot_end_utc,
                "timezone": b.timezone,
                "platform": b.platform,
                "calendar_mode": b.calendar_mode,
                "meeting_link": b.meeting_link,
                "status": b.status,
                "notes": b.notes,
            }
            for b in bookings
        ],
        "followups": [
            {
                "id": f.id,
                "job_type": f.job_type,
                "status": f.status,
                "scheduled_for": f.scheduled_for,
                "last_error": f.last_error,
            }
            for f in followups
        ],
        "qualification_history": [
            {
                "id": q.id,
                "provider": q.provider,
                "model_name": q.model_name,
                "prompt_version": q.prompt_version,
                "validation_status": q.validation_status,
                "repair_attempts": q.repair_attempts,
                "latency_ms": q.latency_ms,
                "cache_hit": q.cache_hit,
                "created_at": q.created_at,
            }
            for q in quals
        ],
        "audit_logs": [
            {
                "id": a.id,
                "trace_id": a.trace_id,
                "workflow_node": a.workflow_node,
                "action": a.action,
                "model_identifier": a.model_identifier,
                "prompt_version": a.prompt_version,
                "decision": a.decision,
                "outcome": a.outcome,
                "duration_ms": a.duration_ms,
                "created_at": a.created_at,
            }
            for a in audits
        ],
    }


@router.patch("/leads/{lead_id}", dependencies=[Depends(require_admin_access)])
def update_lead(
    lead_id: str, payload: LeadUpdateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")

    if payload.assigned_owner is not None:
        old_owner = lead.assigned_owner
        lead.assigned_owner = payload.assigned_owner.strip() or None
        record_activity(
            db,
            lead_id=lead.id,
            activity_type="owner_assigned",
            summary=f"Owner changed from {old_owner or 'unassigned'} to {lead.assigned_owner or 'unassigned'}.",
            actor=payload.reviewer,
        )

    if payload.status:
        target = payload.status.upper()
        try:
            assert_valid_transition(lead.status, target)
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        old = lead.status
        lead.status = target
        if target == "OPTED_OUT":
            lead.opted_out = True
            lead.opt_out_at = lead.opt_out_at or utc_now()
            lead.consent_status = "DENIED"
        record_activity(
            db,
            lead_id=lead.id,
            activity_type="manual_status_change",
            summary=f"Reviewer changed status {old} -> {target}.",
            from_status=old,
            to_status=target,
            actor=payload.reviewer,
            details={"notes": payload.notes},
        )

    if payload.override_classification:
        if not payload.override_reason or not payload.override_reason.strip():
            raise HTTPException(status_code=400, detail="override_reason is required when overriding classification.")
        orig = lead.classification
        lead.classification = payload.override_classification
        lead.score_reason = f"Human override ({payload.reviewer}): {payload.override_reason.strip()}"
        db.add(
            HumanFeedback(
                lead_id=lead.id,
                reviewer=payload.reviewer,
                original_classification=orig,
                corrected_classification=payload.override_classification,
                original_score=lead.score,
                reason=payload.override_reason.strip(),
                disagreement=(orig != payload.override_classification),
            )
        )
        record_activity(
            db,
            lead_id=lead.id,
            activity_type="classification_override",
            summary=f"Classification overridden {orig} -> {payload.override_classification}: {payload.override_reason}",
            actor=payload.reviewer,
        )

    record_audit_log(
        db,
        trace_id=f"manual-{lead.id[:8]}",
        lead_id=lead.id,
        workflow_node="ManualReview",
        action="lead_updated",
        sanitized_input=payload.model_dump(exclude_none=True),
        decision=lead.classification,
        outcome="OK",
    )
    db.commit()
    return _lead_summary_dict(lead)


@router.get("/conversations")
def list_conversations(db: Session = Depends(get_db)) -> dict[str, Any]:
    convs = list(db.scalars(select(Conversation).order_by(Conversation.updated_at.desc()).limit(100)).all())
    items = []
    for c in convs:
        lead = db.get(Lead, c.lead_id)
        if lead is None:
            continue
        last_msg = db.scalar(
            select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at.desc()).limit(1)
        )
        msg_count = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == c.id)) or 0
        items.append(
            {
                "id": c.id,
                "lead_id": lead.id,
                "lead_name": lead.name or lead.instagram_username or "Unnamed Lead",
                "company": lead.company,
                "channel": c.channel,
                "classification": lead.classification,
                "score": lead.score,
                "status": lead.status,
                "opted_out": lead.opted_out,
                "awaiting_type": c.awaiting_type,
                "offered_slots": c.offered_slots or [],
                "message_count": msg_count,
                "last_message": last_msg.body[:120] if last_msg else "",
                "last_message_at": last_msg.created_at if last_msg else c.updated_at,
            }
        )
    return {"items": items}


@router.get("/conversations/{lead_id}")
def get_conversation_messages(lead_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    conv = db.scalar(select(Conversation).where(Conversation.lead_id == lead.id).order_by(Conversation.updated_at.desc()))
    msgs = list(db.scalars(select(Message).where(Message.lead_id == lead.id).order_by(Message.created_at.asc())).all())
    return {
        "lead": _lead_summary_dict(lead),
        "conversation": {
            "id": conv.id if conv else None,
            "awaiting_type": conv.awaiting_type if conv else None,
            "offered_slots": (conv.offered_slots or []) if conv else [],
            "pending_questions": (conv.pending_questions or []) if conv else [],
        },
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "sender_type": m.sender_type,
                "channel": m.channel,
                "template_name": m.template_name,
                "body": m.body,
                "delivery_status": m.delivery_status,
                "is_proactive": m.is_proactive,
                "created_at": m.created_at,
            }
            for m in msgs
        ],
    }


@router.get("/reviews")
def list_handovers(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(HumanHandover).order_by(HumanHandover.created_at.desc())
    if status:
        stmt = stmt.where(HumanHandover.status == status.upper())
    rows = list(db.scalars(stmt.limit(150)).all())
    items = []
    for h in rows:
        lead = db.get(Lead, h.lead_id)
        items.append(
            {
                "id": h.id,
                "lead_id": h.lead_id,
                "lead_name": (lead.name if lead else None) or "Unknown",
                "company": lead.company if lead else None,
                "lead_status": lead.status if lead else None,
                "score": lead.score if lead else 0,
                "classification": lead.classification if lead else None,
                "confidence": lead.confidence if lead else 0.0,
                "priority": h.priority,
                "category": h.category,
                "escalation_reason": h.escalation_reason,
                "recommended_next_action": h.recommended_next_action,
                "snapshot": sanitize_for_log(h.snapshot or {}),
                "status": h.status,
                "assigned_owner": h.assigned_owner,
                "resolution_notes": h.resolution_notes,
                "created_at": h.created_at,
                "resolved_at": h.resolved_at,
            }
        )
    return {"items": items}


@router.post("/reviews/{handover_id}/action", dependencies=[Depends(require_admin_access)])
def act_on_handover(
    handover_id: str, payload: HandoverActionRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    h = db.get(HumanHandover, handover_id)
    if h is None:
        raise HTTPException(status_code=404, detail="Handover task not found.")
    lead = db.get(Lead, h.lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Associated lead not found.")

    if payload.assigned_owner is not None:
        h.assigned_owner = payload.assigned_owner.strip() or None
        lead.assigned_owner = h.assigned_owner
    if payload.notes:
        h.resolution_notes = payload.notes.strip()

    # Apply human field corrections safely
    editable_lead_fields = {"budget_min", "budget_max", "currency", "timeline_days", "decision_maker", "service_category", "company"}
    applied_corrections: dict[str, Any] = {}
    for k, v in (payload.corrected_fields or {}).items():
        if k in editable_lead_fields:
            setattr(lead, k, v)
            applied_corrections[k] = v

    orig_class = lead.classification
    if payload.override_classification:
        lead.classification = payload.override_classification
        if payload.override_reason:
            lead.score_reason = f"Human review override ({payload.reviewer}): {payload.override_reason}"

    if payload.action == "accept":
        h.status = "ACCEPTED"
        if lead.status == "HUMAN_REVIEW":
            assert_valid_transition(lead.status, "HANDED_OVER")
            lead.status = "HANDED_OVER"
    elif payload.action == "resolve":
        h.status = "RESOLVED"
        h.resolved_at = utc_now()
    elif payload.action == "close":
        h.status = "CLOSED"
        h.resolved_at = utc_now()
        if lead.status != "CLOSED" and lead.status != "OPTED_OUT":
            assert_valid_transition(lead.status, "CLOSED")
            lead.status = "CLOSED"

    disagreement = bool(payload.override_classification and payload.override_classification != orig_class) or bool(applied_corrections)
    db.add(
        HumanFeedback(
            lead_id=lead.id,
            handover_id=h.id,
            reviewer=payload.reviewer,
            original_classification=orig_class,
            corrected_classification=payload.override_classification or orig_class,
            original_score=lead.score,
            corrected_fields=applied_corrections,
            reason=payload.override_reason or payload.notes,
            accepted_handover=(payload.action in {"accept", "resolve"}),
            disagreement=disagreement,
        )
    )
    record_activity(
        db,
        lead_id=lead.id,
        activity_type="handover_action",
        summary=f"Handover {payload.action} by {payload.reviewer}."
        + (f" Overrode {orig_class} -> {payload.override_classification}." if payload.override_classification else ""),
        actor=payload.reviewer,
        details={"notes": payload.notes, "corrections": applied_corrections},
    )
    record_audit_log(
        db,
        trace_id=f"review-{h.id[:8]}",
        lead_id=lead.id,
        workflow_node="HumanReview",
        action=f"handover:{payload.action}",
        sanitized_input=payload.model_dump(exclude_none=True),
        decision=h.status,
        outcome="OK",
    )
    db.commit()
    return {"id": h.id, "status": h.status, "lead_status": lead.status, "classification": lead.classification}


@router.get("/reviews/feedback-report")
def get_feedback_report(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = list(db.scalars(select(HumanFeedback).order_by(HumanFeedback.created_at.desc()).limit(200)).all())
    total = len(rows)
    disagreements = [r for r in rows if r.disagreement]
    accepted = [r for r in rows if r.accepted_handover is True]
    return {
        "total_feedback_entries": total,
        "disagreement_count": len(disagreements),
        "agreement_rate": round((total - len(disagreements)) / total, 3) if total else None,
        "accepted_handovers": len(accepted),
        "note": "Feedback is stored for offline policy review only; scoring weights are never altered automatically.",
        "disagreements": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "reviewer": r.reviewer,
                "original_classification": r.original_classification,
                "corrected_classification": r.corrected_classification,
                "original_score": r.original_score,
                "corrected_fields": r.corrected_fields,
                "reason": r.reason,
                "created_at": r.created_at,
            }
            for r in disagreements
        ],
    }


@router.get("/meetings")
def list_meetings(db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = get_settings()
    rows = list(db.scalars(select(MeetingBooking).order_by(MeetingBooking.slot_start_utc.asc())).all())
    items = []
    for b in rows:
        lead = db.get(Lead, b.lead_id)
        items.append(
            {
                "id": b.id,
                "lead_id": b.lead_id,
                "lead_name": (lead.name if lead else None) or "Unknown",
                "company": lead.company if lead else None,
                "primary_source": lead.primary_source if lead else None,
                "booking_reference": b.booking_reference,
                "slot_start_utc": b.slot_start_utc,
                "slot_end_utc": b.slot_end_utc,
                "timezone": b.timezone,
                "platform": b.platform,
                "calendar_mode": b.calendar_mode,
                "meeting_link": b.meeting_link,
                "status": b.status,
                "notes": b.notes,
                "created_at": b.created_at,
            }
        )
    return {"calendar_adapter": cfg.calendar_adapter, "items": items}


@router.get("/meetings/slots")
def list_open_slots(db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = get_settings()
    adapter = build_calendar_adapter(cfg)
    try:
        slots = adapter.get_available_slots(db, timezone_name=cfg.default_timezone, count=6)
        return {
            "calendar_mode": adapter.mode,
            "timezone": cfg.default_timezone,
            "slots": [
                {
                    "index": s.index,
                    "label": s.label,
                    "start_utc": s.start_utc.isoformat(),
                    "end_utc": s.end_utc.isoformat(),
                    "slot_key": s.slot_key,
                }
                for s in slots
            ],
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/meetings/{booking_id}/cancel", dependencies=[Depends(require_admin_access)])
def cancel_meeting(
    booking_id: str, payload: BookingActionRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    b = db.get(MeetingBooking, booking_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Meeting booking not found.")
    b.status = "CANCELLED"
    b.active_slot_key = None  # Releases slot cleanly for rebooking!
    if payload.reason:
        b.notes = f"Cancelled: {payload.reason}"
    record_activity(
        db,
        lead_id=b.lead_id,
        activity_type="meeting_cancelled",
        summary=f"Consultation {b.booking_reference} cancelled; slot released.",
        actor="reviewer",
    )
    db.commit()
    return {"id": b.id, "status": b.status}


@router.get("/logs")
def list_audit_logs(
    node: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    lead_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if node:
        stmt = stmt.where(AuditLog.workflow_node == node)
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome.upper())
    if trace_id:
        stmt = stmt.where(AuditLog.trace_id.ilike(f"%{trace_id.strip()}%"))
    if lead_id:
        stmt = stmt.where(AuditLog.lead_id == lead_id)
    rows = list(db.scalars(stmt.limit(limit)).all())
    return {
        "items": [
            {
                "id": r.id,
                "trace_id": r.trace_id,
                "lead_id": r.lead_id,
                "workflow_node": r.workflow_node,
                "action": r.action,
                "sanitized_input": sanitize_for_log(r.sanitized_input or {}),
                "validated_output": sanitize_for_log(r.validated_output or {}),
                "model_identifier": r.model_identifier,
                "prompt_version": r.prompt_version,
                "decision": r.decision,
                "scoring_signals": r.scoring_signals or {},
                "outcome": r.outcome,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.get("/demo/samples")
def get_simulator_samples() -> dict[str, Any]:
    cfg = get_settings()
    samples_dir = cfg.sample_payloads_dir
    out: list[dict[str, Any]] = []
    if samples_dir.exists():
        for channel_dir in sorted(samples_dir.iterdir()):
            if not channel_dir.is_dir():
                continue
            for file in sorted(channel_dir.glob("*.json")):
                try:
                    data = json.loads(file.read_text(encoding="utf-8"))
                    out.append(data)
                except Exception:
                    continue
    return {"samples": out}


@router.post("/demo/load", dependencies=[Depends(require_admin_access)])
def load_demo_data(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Loads realistic synthetic demo leads idempotently for local dashboard review."""
    cfg = get_settings()
    samples_dir = cfg.sample_payloads_dir
    loaded = 0
    skipped = 0
    if not samples_dir.exists():
        raise HTTPException(status_code=404, detail="sample_payloads directory not found.")

    for channel_dir in sorted(samples_dir.iterdir()):
        if not channel_dir.is_dir():
            continue
        for file in sorted(channel_dir.glob("*.json")):
            item = json.loads(file.read_text(encoding="utf-8"))
            if not item.get("include_in_demo_seed", True):
                continue
            channel = item.get("channel", "website")
            payload = item.get("payload", {})
            if channel == "instagram":
                resp = ingest_instagram_lead(
                    db, InstagramWebhookPayload.model_validate(payload), is_synthetic_demo=True
                )
            else:
                resp = ingest_website_lead(
                    db, WebsiteLeadPayload.model_validate(payload), is_synthetic_demo=True
                )
            if resp.idempotent_replay:
                skipped += 1
            else:
                loaded += 1
    return {"loaded": loaded, "skipped_idempotent": skipped, "note": "Synthetic demo records only."}


@router.get("/evaluation/dataset")
def get_dataset_summary() -> dict[str, Any]:
    cfg = get_settings()
    ds_path = cfg.evaluation_dir / "datasets" / "leads_v1.json"
    if not ds_path.exists():
        return {"exists": False, "total_scenarios": 0, "categories": {}}
    data = json.loads(ds_path.read_text(encoding="utf-8"))
    scenarios = data.get("scenarios", [])
    cats = Counter(s.get("category", "unknown") for s in scenarios)
    splits = Counter(s.get("split", "held_out") for s in scenarios)
    return {
        "exists": True,
        "dataset_version": data.get("dataset_version", "v1"),
        "total_scenarios": len(scenarios),
        "categories": dict(cats),
        "splits": dict(splits),
    }


@router.get("/evaluation/latest")
def get_latest_evaluation() -> dict[str, Any]:
    cfg = get_settings()
    res_dir = cfg.evaluation_dir / "results"
    comp_path = res_dir / "comparison.json"
    v1_path = res_dir / "v1_results.json"
    v2_path = res_dir / "v2_results.json"

    if not comp_path.exists() and not v1_path.exists() and not v2_path.exists():
        return {
            "has_results": False,
            "message": "No evaluation results found yet. Run evaluation/scripts/run_eval.py to generate real measured metrics.",
        }

    # Also detect if live gemini results exist separately
    live_comp_path = res_dir / "comparison_gemini.json"
    active_comp = live_comp_path if live_comp_path.exists() else comp_path
    comparison = json.loads(active_comp.read_text(encoding="utf-8")) if active_comp.exists() else None
    v1 = json.loads(v1_path.read_text(encoding="utf-8")) if v1_path.exists() else None
    v2 = json.loads(v2_path.read_text(encoding="utf-8")) if v2_path.exists() else None

    available_files = sorted(p.name for p in res_dir.glob("*.json")) if res_dir.exists() else []
    return {
        "has_results": True,
        "comparison": comparison,
        "v1": v1,
        "v2": v2,
        "available_files": available_files,
    }


@router.get("/evaluation/download/{filename}")
def download_evaluation_json(filename: str) -> FileResponse:
    cfg = get_settings()
    # Strict path traversal protection
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    target: Path = (cfg.evaluation_dir / "results" / filename).resolve()
    res_root = (cfg.evaluation_dir / "results").resolve()
    if res_root not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Evaluation file not found.")
    return FileResponse(target, media_type="application/json", filename=filename)
