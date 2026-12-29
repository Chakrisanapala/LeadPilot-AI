"""Code-enforced lead lifecycle state machine.

Every status change in the backend MUST pass through `assert_valid_transition`
or `transition_lead_status`. The LLM can never change status directly.
"""

from __future__ import annotations

LEAD_STATUSES: tuple[str, ...] = (
    "NEW",
    "QUALIFYING",
    "AWAITING_REPLY",
    "SCORED",
    "FOLLOWUP_SCHEDULED",
    "FOLLOWUP_SENT",
    "BOOKING_IN_PROGRESS",
    "MEETING_BOOKED",
    "HUMAN_REVIEW",
    "HANDED_OVER",
    "NURTURE",
    "PARKED",
    "CLOSED",
    "OPTED_OUT",
    "FAILED",
)

TERMINAL_STATUSES = {"CLOSED"}

# Active states from which opt-out and sensitive human escalation are always permitted
ACTIVE_STATES = {
    "NEW",
    "QUALIFYING",
    "AWAITING_REPLY",
    "SCORED",
    "FOLLOWUP_SCHEDULED",
    "FOLLOWUP_SENT",
    "BOOKING_IN_PROGRESS",
    "MEETING_BOOKED",
    "HUMAN_REVIEW",
    "HANDED_OVER",
    "NURTURE",
    "PARKED",
    "FAILED",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"QUALIFYING", "HUMAN_REVIEW", "OPTED_OUT", "FAILED", "PARKED"},
    "QUALIFYING": {"AWAITING_REPLY", "SCORED", "HUMAN_REVIEW", "OPTED_OUT", "FAILED"},
    "AWAITING_REPLY": {
        "QUALIFYING",
        "SCORED",
        "FOLLOWUP_SENT",
        "NURTURE",
        "HUMAN_REVIEW",
        "OPTED_OUT",
        "FAILED",
        "PARKED",
    },
    "SCORED": {
        "BOOKING_IN_PROGRESS",
        "FOLLOWUP_SCHEDULED",
        "FOLLOWUP_SENT",
        "NURTURE",
        "PARKED",
        "HUMAN_REVIEW",
        "AWAITING_REPLY",
        "OPTED_OUT",
        "FAILED",
        "CLOSED",
    },
    "FOLLOWUP_SCHEDULED": {
        "FOLLOWUP_SENT",
        "QUALIFYING",
        "BOOKING_IN_PROGRESS",
        "HUMAN_REVIEW",
        "OPTED_OUT",
        "PARKED",
        "NURTURE",
        "FAILED",
        "CLOSED",
    },
    "FOLLOWUP_SENT": {
        "QUALIFYING",
        "FOLLOWUP_SCHEDULED",
        "BOOKING_IN_PROGRESS",
        "HUMAN_REVIEW",
        "OPTED_OUT",
        "PARKED",
        "NURTURE",
        "CLOSED",
        "FAILED",
    },
    "BOOKING_IN_PROGRESS": {
        "MEETING_BOOKED",
        "QUALIFYING",
        "FOLLOWUP_SCHEDULED",
        "HUMAN_REVIEW",
        "OPTED_OUT",
        "PARKED",
        "CLOSED",
        "FAILED",
    },
    "MEETING_BOOKED": {
        "BOOKING_IN_PROGRESS",
        "QUALIFYING",
        "HUMAN_REVIEW",
        "OPTED_OUT",
        "CLOSED",
        "HANDED_OVER",
    },
    "HUMAN_REVIEW": {
        "HANDED_OVER",
        "SCORED",
        "QUALIFYING",
        "BOOKING_IN_PROGRESS",
        "FOLLOWUP_SCHEDULED",
        "NURTURE",
        "PARKED",
        "OPTED_OUT",
        "CLOSED",
    },
    "HANDED_OVER": {"CLOSED", "HUMAN_REVIEW", "OPTED_OUT", "NURTURE", "PARKED", "BOOKING_IN_PROGRESS"},
    "NURTURE": {"QUALIFYING", "FOLLOWUP_SCHEDULED", "FOLLOWUP_SENT", "HUMAN_REVIEW", "OPTED_OUT", "PARKED", "CLOSED"},
    "PARKED": {"QUALIFYING", "HUMAN_REVIEW", "OPTED_OUT", "CLOSED"},
    "OPTED_OUT": {"HUMAN_REVIEW", "CLOSED"},  # Cannot re-enter automated sales/marketing workflows
    "FAILED": {"QUALIFYING", "HUMAN_REVIEW", "OPTED_OUT", "PARKED", "CLOSED"},
    "CLOSED": {"HUMAN_REVIEW"},  # Explicit human reopen only
}


class InvalidStateTransitionError(ValueError):
    """Raised when code attempts an illegal lead status transition."""


def can_transition(from_status: str, to_status: str) -> bool:
    if from_status == to_status:
        return from_status in LEAD_STATUSES
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def assert_valid_transition(from_status: str, to_status: str) -> None:
    if from_status not in LEAD_STATUSES:
        raise InvalidStateTransitionError(f"Unknown current status: {from_status!r}")
    if to_status not in LEAD_STATUSES:
        raise InvalidStateTransitionError(f"Unknown target status: {to_status!r}")
    if from_status == to_status:
        return
    if to_status not in ALLOWED_TRANSITIONS.get(from_status, set()):
        raise InvalidStateTransitionError(
            f"Illegal lead status transition: {from_status} -> {to_status}"
        )
