"""Audit trail, activity timeline, and error queue persistence helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.database.models import Activity, AuditLog, FailedJob
from app.database.session import utc_now
from app.utils.masking import mask_text, sanitize_for_log


def record_audit_log(
    db: Session,
    *,
    trace_id: str,
    lead_id: str | None,
    workflow_node: str,
    action: str,
    sanitized_input: dict[str, Any] | None = None,
    validated_output: dict[str, Any] | None = None,
    model_identifier: str | None = None,
    prompt_version: str | None = None,
    decision: str | None = None,
    scoring_signals: dict[str, Any] | None = None,
    outcome: str = "OK",
    duration_ms: float = 0.0,
) -> AuditLog:
    row = AuditLog(
        trace_id=trace_id,
        lead_id=lead_id,
        workflow_node=workflow_node,
        action=action,
        sanitized_input=sanitize_for_log(sanitized_input or {}),
        validated_output=sanitize_for_log(validated_output or {}),
        model_identifier=model_identifier,
        prompt_version=prompt_version,
        decision=decision,
        scoring_signals=scoring_signals or {},
        outcome=outcome,
        duration_ms=round(duration_ms, 2),
    )
    db.add(row)
    return row


def record_activity(
    db: Session,
    *,
    lead_id: str,
    activity_type: str,
    summary: str,
    from_status: str | None = None,
    to_status: str | None = None,
    actor: str = "system",
    details: dict[str, Any] | None = None,
    trace_id: str | None = None,
) -> Activity:
    row = Activity(
        lead_id=lead_id,
        activity_type=activity_type,
        summary=mask_text(summary),
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        details=sanitize_for_log(details or {}),
        trace_id=trace_id,
    )
    db.add(row)
    return row


def enqueue_failed_job(
    db: Session,
    *,
    trace_id: str,
    error_category: str,
    failed_step: str,
    error_message: str,
    lead_id: str | None = None,
    inbound_event_id: str | None = None,
    payload_snapshot: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> FailedJob:
    if idempotency_key:
        from sqlalchemy import select

        existing = db.scalar(
            select(FailedJob).where(FailedJob.idempotency_key == idempotency_key)
        )
        if existing is not None:
            existing.retry_count += 1
            existing.last_attempt_at = utc_now()
            existing.sanitized_error = mask_text(error_message)[:1500]
            return existing

    job = FailedJob(
        trace_id=trace_id,
        lead_id=lead_id,
        inbound_event_id=inbound_event_id,
        error_category=error_category,
        failed_step=failed_step,
        sanitized_error=mask_text(error_message)[:1500],
        payload_snapshot=sanitize_for_log(payload_snapshot or {}),
        idempotency_key=idempotency_key,
        retry_count=0,
        resolution_status="UNRESOLVED",
        last_attempt_at=utc_now(),
    )
    db.add(job)
    return job
