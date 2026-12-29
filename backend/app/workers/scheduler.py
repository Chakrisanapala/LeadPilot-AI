"""Deterministic follow-up & clarification-timeout processor (supports test clock).

Allows reviewers to verify clarification timeouts and scheduled warm reminders
without waiting 24 hours.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Conversation, FollowupJob, Lead
from app.database.session import ensure_utc, utc_now
from app.integrations.delivery import SimulatedDeliveryAdapter
from app.services.audit import record_activity
from app.services.settings_service import get_effective_runtime_policy
from app.services.templates import render_cold_nurture_message, render_warm_followup_message
from app.workflows.graph import _dispatch_message, _safe_transition


def run_due_followups(
    db: Session,
    *,
    as_of: datetime | None = None,
    delivery_adapter: SimulatedDeliveryAdapter | None = None,
) -> dict[str, Any]:
    """Executes all `SCHEDULED` FollowupJobs whose `scheduled_for <= as_of`."""
    now = ensure_utc(as_of) or utc_now()
    adapter = delivery_adapter or SimulatedDeliveryAdapter()
    policy = get_effective_runtime_policy(db)

    jobs = list(
        db.scalars(
            select(FollowupJob).where(FollowupJob.status == "SCHEDULED").order_by(FollowupJob.scheduled_for)
        ).all()
    )

    processed: list[dict[str, Any]] = []
    skipped = 0
    for job in jobs:
        due = ensure_utc(job.scheduled_for) or now
        if due > now:
            skipped += 1
            continue

        lead = db.get(Lead, job.lead_id)
        if lead is None:
            job.status = "CANCELLED"
            job.last_error = "Lead record missing."
            continue

        if lead.opted_out or lead.status in {"OPTED_OUT", "CLOSED", "HUMAN_REVIEW", "HANDED_OVER", "MEETING_BOOKED", "PARKED"}:
            job.status = "SUPPRESSED"
            job.last_error = f"Suppressed because lead status is {lead.status} (opted_out={lead.opted_out})."
            job.executed_at = now
            processed.append({"job_id": job.id, "lead_id": lead.id, "outcome": "SUPPRESSED"})
            continue

        conv = db.get(Conversation, job.conversation_id) if job.conversation_id else None
        if conv is None:
            conv = Conversation(lead_id=lead.id, channel=lead.primary_source, state="OPEN", state_snapshot={})
            db.add(conv)
            db.flush()

        if job.job_type == "clarification_timeout":
            # Score conservatively without further inventing details
            conv.awaiting_type = "none"
            if lead.classification == "COLD" and lead.score < 25:
                lead.next_followup_at = None
                _safe_transition(db, lead, "PARKED", f"sched-{job.id[:8]}", actor="scheduler", reason="No reply to clarification; parked conservatively.")
                job.status = "DISPATCHED"
                job.executed_at = now
                processed.append({"job_id": job.id, "lead_id": lead.id, "outcome": "PARKED_CONSERVATIVELY"})
                continue
            body = (
                render_warm_followup_message(
                    name=lead.name,
                    business_need=lead.business_need,
                    service_category=lead.service_category,
                    missing_fields=lead.missing_fields or [],
                )
                if lead.classification == "WARM"
                else render_cold_nurture_message(
                    name=lead.name,
                    business_need=lead.business_need,
                    service_category=lead.service_category,
                )
            )
        else:
            body = render_warm_followup_message(
                name=lead.name,
                business_need=lead.business_need,
                service_category=lead.service_category,
                missing_fields=lead.missing_fields or [],
            )

        status = _dispatch_message(
            db,
            lead=lead,
            conversation=conv,
            delivery_adapter=adapter,
            template_name=job.template_name,
            body=body,
            is_proactive=True,
            policy=policy,
            trace_id=f"sched-{job.id[:8]}",
            idempotency_key=f"job_dispatch:{job.id}",
            meta={"job_type": job.job_type},
        )
        job.status = "DISPATCHED" if status in {"SIMULATED", "SENT"} else status
        job.executed_at = now
        if status in {"SIMULATED", "SENT"}:
            target_status = "FOLLOWUP_SENT" if lead.classification != "COLD" else "NURTURE"
            _safe_transition(db, lead, target_status, f"sched-{job.id[:8]}", actor="scheduler", reason=f"Executed scheduled {job.job_type}.")
            record_activity(
                db,
                lead_id=lead.id,
                activity_type="scheduled_followup_executed",
                summary=f"Executed due {job.job_type} (status={status}).",
                actor="scheduler",
            )
        processed.append({"job_id": job.id, "lead_id": lead.id, "outcome": status, "job_type": job.job_type})

    db.commit()
    return {"as_of": now.isoformat(), "processed_count": len(processed), "remaining_future": skipped, "results": processed}


def advance_clock_and_process(db: Session, hours: float = 25.0) -> dict[str, Any]:
    """Convenience deterministic test clock helper for live demo & timeout tests."""
    return run_due_followups(db, as_of=utc_now() + timedelta(hours=hours))
