"""Deterministic approved message template renderer."""

from __future__ import annotations

from app.agents.prompt_loader import load_message_templates
from app.integrations.calendar import CalendarSlot


def _service_label(service_category: str | None) -> str:
    if not service_category or service_category == "out_of_scope":
        return "technology services"
    return service_category.replace("_", " ")


def _greeting_name(name: str | None) -> str:
    if not name or not name.strip():
        return "there"
    first = name.strip().split()[0]
    if first.startswith("@"):
        return first
    return first[:40]


def render_clarification_message(
    *, name: str | None, business_need: str | None, service_category: str | None, questions: list[str]
) -> str:
    templates = load_message_templates()
    req = business_need or f"your {_service_label(service_category)} enquiry"
    q_lines = "\n".join(f"{i}. {q}" for i, q in enumerate(questions[:2], start=1))
    return templates["clarification"]["body"].format(
        greeting_name=_greeting_name(name),
        requirement_phrase=req,
        questions_block=q_lines,
    )


def render_booking_invite_message(
    *,
    name: str | None,
    business_need: str | None,
    service_category: str | None,
    slots: list[CalendarSlot],
    timezone: str,
    platform: str = "Google Meet",
    calendar_mode: str = "simulated",
) -> str:
    templates = load_message_templates()
    req = business_need or f"your {_service_label(service_category)} project"
    slots_block = "\n".join(f"{s.index}. {s.label}" for s in slots)
    sim_note = (
        "simulated local calendar for demo" if calendar_mode == "simulated" else "live calendar"
    )
    return templates["hot_booking_invite"]["body"].format(
        greeting_name=_greeting_name(name),
        service_label=_service_label(service_category),
        requirement_phrase=req,
        meeting_platform=platform,
        simulation_note=sim_note,
        timezone=timezone,
        slots_block=slots_block,
    )


def render_booking_confirmation_message(
    *,
    name: str | None,
    business_need: str | None,
    service_category: str | None,
    slot_label: str,
    timezone: str,
    platform: str,
    booking_reference: str,
    meeting_link: str | None,
    calendar_mode: str,
) -> str:
    templates = load_message_templates()
    req = business_need or f"your {_service_label(service_category)} project"
    if meeting_link and calendar_mode != "simulated":
        link_line = f"Meeting link: {meeting_link}"
    else:
        link_line = "Meeting link: [Simulated booking — no live Meet link or external invite was generated.]"
    return templates["booking_confirmation"]["body"].format(
        greeting_name=_greeting_name(name),
        requirement_phrase=req,
        slot_label=slot_label,
        timezone=timezone,
        meeting_platform=platform,
        booking_reference=booking_reference,
        meeting_link_line=link_line,
    )


def render_slot_unavailable_message(
    *, name: str | None, slots: list[CalendarSlot], timezone: str
) -> str:
    templates = load_message_templates()
    slots_block = "\n".join(f"{s.index}. {s.label}" for s in slots)
    return templates["booking_slot_unavailable"]["body"].format(
        greeting_name=_greeting_name(name),
        timezone=timezone,
        slots_block=slots_block,
    )


def render_warm_followup_message(
    *,
    name: str | None,
    business_need: str | None,
    service_category: str | None,
    missing_fields: list[str],
) -> str:
    templates = load_message_templates()
    req = business_need or f"your {_service_label(service_category)} requirement"
    if "budget" in missing_fields and "timeline" in missing_fields:
        next_q = "your approximate budget range and preferred launch timeline"
    elif "budget" in missing_fields:
        next_q = "your approximate budget range for this work"
    elif "timeline" in missing_fields:
        next_q = "your preferred timeline to get started"
    elif "decision_maker" in missing_fields:
        next_q = "who else would be involved in reviewing options"
    else:
        next_q = "any additional details or questions on scope"
    return templates["warm_followup"]["body"].format(
        greeting_name=_greeting_name(name),
        service_label=_service_label(service_category),
        requirement_phrase=req,
        next_question_phrase=next_q,
    )


def render_cold_nurture_message(
    *, name: str | None, business_need: str | None, service_category: str | None
) -> str:
    templates = load_message_templates()
    req = business_need or f"your {_service_label(service_category)} note"
    return templates["cold_nurture"]["body"].format(
        greeting_name=_greeting_name(name),
        requirement_phrase=req,
    )


def render_human_escalation_ack(*, name: str | None) -> str:
    templates = load_message_templates()
    return templates["human_escalation_ack"]["body"].format(greeting_name=_greeting_name(name))


def render_opt_out_confirmation() -> str:
    templates = load_message_templates()
    return templates["opt_out_confirmation"]["body"]
