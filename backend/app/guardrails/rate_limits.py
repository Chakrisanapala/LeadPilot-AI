"""Deterministic outbound messaging rate limits and opt-out suppression checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Lead, Message
from app.database.session import ensure_utc, utc_now


@dataclass
class DispatchPolicyResult:
    allowed: bool
    status: str  # OK | SUPPRESSED | RATE_LIMITED
    reason: str


def check_dispatch_allowed(
    db: Session,
    lead: Lead,
    *,
    is_proactive: bool,
    template_name: str | None = None,
    max_proactive_per_7_days: int = 3,
    min_interval_hours: int = 24,
    now: datetime | None = None,
) -> DispatchPolicyResult:
    """Enforces consent, opt-out suppression, and proactive message rate limits.

    Rules:
    - Opted-out leads receive NO automated sales/marketing/follow-up messages.
      Only a one-time opt-out confirmation (`opt_out_confirmation`) is permitted.
    - Explicit contact consent denial (`DENIED`) suppresses proactive outreach.
    - Proactive messages are capped at `max_proactive_per_7_days` per 7-day rolling window
      and require at least `min_interval_hours` since the last proactive message.
    - Direct conversational replies (e.g. answering a lead's reply, booking confirmation,
      clarification right after inbound message) bypass the 24h proactive interval
      but remain blocked after opt-out.
    """
    current_time = ensure_utc(now) or utc_now()

    if lead.opted_out and template_name != "opt_out_confirmation":
        return DispatchPolicyResult(
            allowed=False,
            status="SUPPRESSED",
            reason="Lead has opted out; all automated outreach is permanently suppressed.",
        )

    if not is_proactive:
        return DispatchPolicyResult(allowed=True, status="OK", reason="Direct transactional/conversational reply permitted.")

    if lead.consent_status == "DENIED":
        return DispatchPolicyResult(
            allowed=False,
            status="SUPPRESSED",
            reason="Lead explicitly denied contact consent; proactive outreach suppressed.",
        )

    window_start = current_time - timedelta(days=7)
    recent_messages = list(
        db.scalars(
            select(Message).where(
                Message.lead_id == lead.id,
                Message.direction == "outbound",
                Message.is_proactive.is_(True),
                Message.delivery_status.in_(["SIMULATED", "SENT", "SCHEDULED"]),
            )
        ).all()
    )
    in_window = [
        m
        for m in recent_messages
        if (ensure_utc(m.created_at) or current_time) >= window_start
    ]
    if len(in_window) >= max_proactive_per_7_days:
        return DispatchPolicyResult(
            allowed=False,
            status="SUPPRESSED",
            reason=(
                f"Proactive rate limit reached ({len(in_window)}/{max_proactive_per_7_days} "
                "messages in the last 7 days)."
            ),
        )

    if in_window:
        last_sent = max((ensure_utc(m.created_at) or current_time) for m in in_window)
        elapsed_hours = (current_time - last_sent).total_seconds() / 3600.0
        if elapsed_hours < min_interval_hours:
            return DispatchPolicyResult(
                allowed=False,
                status="SUPPRESSED",
                reason=(
                    f"Minimum proactive interval not met ({elapsed_hours:.1f}h < {min_interval_hours}h)."
                ),
            )

    return DispatchPolicyResult(allowed=True, status="OK", reason="Proactive dispatch permitted.")
