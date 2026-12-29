"""Explicit LangGraph StateGraph orchestrating the end-to-end lead workflow.

Every node is small, focused, typed, timed, and auditable.
No uncontrolled loops: every branch terminates deterministically.
"""

from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.base import BaseLLMProvider
from app.agents.qualifier import LeadQualifier, QualificationOutcome
from app.core.config import Settings
from app.core.logging import get_logger
from app.database.models import (
    Conversation,
    FollowupJob,
    HumanHandover,
    InboundEvent,
    Lead,
    LeadScore,
    Message,
    QualificationResult,
)
from app.database.session import utc_now
from app.guardrails.rate_limits import check_dispatch_allowed
from app.guardrails.safety import SafetyCheckResult, inspect_inbound_safety
from app.integrations.calendar import BaseCalendarAdapter
from app.integrations.delivery import DeliveryFailureError, SimulatedDeliveryAdapter
from app.schemas.lead import NormalizedLeadInput
from app.schemas.qualification import QualificationExtraction, ScoringResult
from app.scoring.scorer import calculate_score, is_hot_potential_missing_budget
from app.services.audit import enqueue_failed_job, record_activity, record_audit_log
from app.services.identity import IdentityResolution, resolve_lead_identity
from app.services.templates import (
    render_booking_invite_message,
    render_clarification_message,
    render_cold_nurture_message,
    render_human_escalation_ack,
    render_opt_out_confirmation,
    render_warm_followup_message,
)
from app.workflows.state_machine import InvalidStateTransitionError, assert_valid_transition

logger = get_logger(__name__)


class LeadWorkflowState(TypedDict, total=False):
    trace_id: str
    normalized: NormalizedLeadInput
    inbound_event_id: str
    is_reply: bool
    is_synthetic_demo: bool
    existing_lead_id: str | None
    conversation_context: str
    prompt_version: str
    policy: dict[str, Any]

    # Mutable runtime results
    lead_id: str | None
    conversation_id: str | None
    dedup_action: str
    conflict_details: str | None
    consent_status: str
    already_opted_out: bool
    safety: SafetyCheckResult
    qualification: QualificationOutcome
    merged_extraction: QualificationExtraction
    missing_fields: list[str]
    clarifying_questions: list[str]
    scoring: ScoringResult
    route: str  # OPT_OUT | HUMAN_REVIEW | CLARIFY | BOOKING | FOLLOWUP | NURTURE | PARK | FAILED
    route_reason: str
    generated_message: str | None
    delivery_status: str | None
    handover_id: str | None
    error_message: str | None
    error_category: str | None
    steps: list[dict[str, Any]]


def _append_step(
    state: LeadWorkflowState,
    node: str,
    status: str,
    t0: float,
    summary: str,
    details: dict[str, Any] | None = None,
) -> None:
    duration = round((time.perf_counter() - t0) * 1000.0, 2)
    steps = list(state.get("steps") or [])
    steps.append(
        {
            "node": node,
            "status": status,
            "duration_ms": duration,
            "summary": summary,
            "details": details or {},
        }
    )
    state["steps"] = steps


def _safe_transition(db: Session, lead: Lead, to_status: str, trace_id: str, actor: str = "workflow", reason: str = "") -> None:
    old = lead.status
    if old == to_status:
        return
    try:
        assert_valid_transition(old, to_status)
    except InvalidStateTransitionError as exc:
        enqueue_failed_job(
            db,
            trace_id=trace_id,
            lead_id=lead.id,
            error_category="invalid_transition",
            failed_step="transition_lead_status",
            error_message=str(exc),
        )
        raise
    lead.status = to_status
    record_activity(
        db,
        lead_id=lead.id,
        activity_type="status_change",
        summary=reason or f"Status transitioned from {old} to {to_status}.",
        from_status=old,
        to_status=to_status,
        actor=actor,
        trace_id=trace_id,
    )


def _cancel_pending_followups(db: Session, lead_id: str, reason: str) -> int:
    from sqlalchemy import select

    jobs = list(
        db.scalars(
            select(FollowupJob).where(
                FollowupJob.lead_id == lead_id,
                FollowupJob.status == "SCHEDULED",
            )
        ).all()
    )
    for job in jobs:
        job.status = "CANCELLED"
        job.last_error = reason
    return len(jobs)


def _dispatch_message(
    db: Session,
    *,
    lead: Lead,
    conversation: Conversation,
    delivery_adapter: SimulatedDeliveryAdapter,
    template_name: str,
    body: str,
    is_proactive: bool,
    policy: dict[str, Any],
    trace_id: str,
    idempotency_key: str,
    meta: dict[str, Any] | None = None,
) -> str:
    gate = check_dispatch_allowed(
        db,
        lead,
        is_proactive=is_proactive,
        template_name=template_name,
        max_proactive_per_7_days=int(policy.get("max_proactive_followups_per_7_days", 3)),
        min_interval_hours=int(policy.get("min_followup_interval_hours", 24)),
    )
    if not gate.allowed:
        msg = Message(
            conversation_id=conversation.id,
            lead_id=lead.id,
            direction="outbound",
            sender_type="assistant",
            channel=conversation.channel,
            template_name=template_name,
            body=body,
            delivery_status="SUPPRESSED",
            is_proactive=is_proactive,
            idempotency_key=idempotency_key,
            meta={**(meta or {}), "suppression_reason": gate.reason},
        )
        db.add(msg)
        record_activity(
            db,
            lead_id=lead.id,
            activity_type="message_suppressed",
            summary=f"Outbound {template_name} suppressed: {gate.reason}",
            trace_id=trace_id,
        )
        return "SUPPRESSED"

    try:
        result = delivery_adapter.send(
            body=body,
            recipient_hint=lead.email or lead.phone or lead.instagram_id or lead.id,
            channel=conversation.channel,
        )
        status = result.status
        msg_meta = dict(meta or {})
        if result.error:
            msg_meta["guardrail_error"] = result.error
    except DeliveryFailureError as exc:
        status = "FAILED"
        msg_meta = {**(meta or {}), "delivery_error": str(exc)}
        enqueue_failed_job(
            db,
            trace_id=trace_id,
            lead_id=lead.id,
            error_category="delivery_failure",
            failed_step="dispatch_message",
            error_message=str(exc),
            payload_snapshot={"template_name": template_name, "channel": conversation.channel},
            idempotency_key=f"delivery_fail:{idempotency_key}",
        )

    msg = Message(
        conversation_id=conversation.id,
        lead_id=lead.id,
        direction="outbound",
        sender_type="assistant",
        channel=conversation.channel,
        template_name=template_name,
        body=body,
        delivery_status=status,
        is_proactive=is_proactive,
        idempotency_key=idempotency_key,
        meta=msg_meta,
    )
    db.add(msg)
    return status


def _get_or_create_conversation(db: Session, lead: Lead, channel: str) -> Conversation:
    from sqlalchemy import select

    conv = db.scalar(
        select(Conversation).where(Conversation.lead_id == lead.id).order_by(Conversation.updated_at.desc())
    )
    if conv is None:
        conv = Conversation(lead_id=lead.id, channel=channel, state="OPEN", state_snapshot={})
        db.add(conv)
        db.flush()
    return conv


def _merge_with_existing_lead(
    extraction: QualificationExtraction, lead: Lead, normalized: NormalizedLeadInput
) -> QualificationExtraction:
    """Preserves previously confirmed non-null lead facts when merging a follow-up reply."""
    data = extraction.model_dump()
    if not data.get("name") and (lead.name or normalized.sender_name):
        data["name"] = lead.name or normalized.sender_name
    if not data.get("company") and (lead.company or normalized.company):
        data["company"] = lead.company or normalized.company
    if not data.get("location") and (lead.location or normalized.location):
        data["location"] = lead.location or normalized.location
    if not data.get("contact_email") and (lead.email or normalized.email):
        data["contact_email"] = lead.email or normalized.email
    if not data.get("contact_phone") and (lead.phone or normalized.phone):
        data["contact_phone"] = lead.phone or normalized.phone
    if not data.get("business_need") and lead.business_need:
        data["business_need"] = lead.business_need
    if not data.get("service_category") and lead.service_category:
        data["service_category"] = lead.service_category
    if data.get("budget_min") is None and lead.budget_min is not None:
        data["budget_min"] = lead.budget_min
    if data.get("budget_max") is None and lead.budget_max is not None:
        data["budget_max"] = lead.budget_max
    if not data.get("currency") and lead.currency:
        data["currency"] = lead.currency
    if data.get("timeline_days") is None and lead.timeline_days is not None:
        data["timeline_days"] = lead.timeline_days
    if data.get("decision_maker") is None and lead.decision_maker is not None:
        data["decision_maker"] = lead.decision_maker
    # If new extraction is high/medium null on reply, retain earlier intent
    if not data.get("purchase_intent") and lead.purchase_intent:
        data["purchase_intent"] = lead.purchase_intent
    return QualificationExtraction.model_validate(data)


def compile_lead_workflow(
    db: Session,
    *,
    settings: Settings,
    llm_provider: BaseLLMProvider,
    delivery_adapter: SimulatedDeliveryAdapter,
    calendar_adapter: BaseCalendarAdapter,
) -> Any:
    """Builds and compiles the LangGraph workflow bound to request-scoped dependencies."""
    qualifier = LeadQualifier(provider=llm_provider, settings=settings)

    def receive_lead(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        n = state["normalized"]
        _append_step(
            state,
            "ReceiveLead",
            "OK",
            t0,
            f"Received {n.source} ({n.event_type}) event {n.external_event_id}.",
            {"source": n.source, "event_type": n.event_type},
        )
        return state

    def validate_payload(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        n = state["normalized"]
        if not n.message or not n.message.strip():
            state["error_category"] = "validation_error"
            state["error_message"] = "Message body cannot be empty."
            _append_step(state, "ValidatePayload", "ERROR", t0, "Payload rejected: empty message.")
            return state
        _append_step(state, "ValidatePayload", "OK", t0, "Schema validation passed.")
        return state

    def normalize_lead(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        n = state["normalized"]
        _append_step(
            state,
            "NormalizeLead",
            "OK",
            t0,
            f"Normalized into unified schema (email={'yes' if n.email else 'no'}, phone={'yes' if n.phone else 'no'}).",
            {"is_fallback_event_id": n.is_fallback_event_id, "consent": n.contact_consent},
        )
        return state

    def resolve_identity(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        n = state["normalized"]
        if state.get("existing_lead_id"):
            lead = db.get(Lead, state["existing_lead_id"])
            if lead is not None:
                state["lead_id"] = lead.id
                state["dedup_action"] = "reply_resumed"
                state["already_opted_out"] = bool(lead.opted_out)
                lead.last_interaction_at = n.event_timestamp
                _append_step(state, "ResolveIdentity", "OK", t0, f"Resumed existing lead {lead.id[:8]}.")
                return state

        res: IdentityResolution = resolve_lead_identity(
            db, n, is_synthetic_demo=bool(state.get("is_synthetic_demo", False))
        )
        state["lead_id"] = res.lead.id
        state["dedup_action"] = res.action
        state["conflict_details"] = res.conflict_details
        state["already_opted_out"] = bool(res.lead.opted_out)

        event_row = db.get(InboundEvent, state["inbound_event_id"])
        if event_row is not None:
            event_row.lead_id = res.lead.id
            event_row.dedup_action = res.action

        if res.action == "merged":
            record_activity(
                db,
                lead_id=res.lead.id,
                activity_type="dedup_merged",
                summary=f"Cross-channel enquiry from {n.source} merged into canonical lead.",
                details={"sources": res.lead.sources, "event_id": n.external_event_id},
                trace_id=state["trace_id"],
            )
        elif res.action == "conflict_review":
            record_activity(
                db,
                lead_id=res.lead.id,
                activity_type="identity_conflict",
                summary=res.conflict_details or "Conflicting identifiers detected.",
                details={"matched_lead_ids": res.matched_lead_ids},
                trace_id=state["trace_id"],
            )
        _append_step(
            state,
            "ResolveIdentity",
            "WARN" if res.action == "conflict_review" else "OK",
            t0,
            f"Identity resolution: {res.action} (lead {res.lead.id[:8]}).",
            {"dedup_action": res.action, "conflict": bool(res.conflict_details)},
        )
        return state

    def check_consent(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        conv = _get_or_create_conversation(db, lead, state["normalized"].source)
        state["conversation_id"] = conv.id
        # Record inbound message in conversation log (idempotent per event)
        in_msg_key = f"in:{state['inbound_event_id']}"
        from sqlalchemy import select

        if not db.scalar(select(Message).where(Message.idempotency_key == in_msg_key)):
            db.add(
                Message(
                    conversation_id=conv.id,
                    lead_id=lead.id,
                    direction="inbound",
                    sender_type="customer",
                    channel=state["normalized"].source,
                    body=state["normalized"].message,
                    delivery_status="SENT",
                    is_proactive=False,
                    idempotency_key=in_msg_key,
                    meta={"event_type": state["normalized"].event_type},
                )
            )
        state["consent_status"] = lead.consent_status
        _append_step(
            state,
            "CheckConsent",
            "WARN" if lead.opted_out or lead.consent_status == "DENIED" else "OK",
            t0,
            f"Consent: {lead.consent_status}, opted_out={lead.opted_out}.",
        )
        return state

    def detect_sensitive_content(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        safety = inspect_inbound_safety(state["normalized"].message)
        state["safety"] = safety
        status = "WARN" if safety.flags else "OK"
        summary = (
            f"Safety flags detected: {', '.join(safety.flags)}."
            if safety.flags
            else "No opt-out, sensitive escalation, or injection signals detected."
        )
        _append_step(
            state,
            "DetectSensitiveContent",
            status,
            t0,
            summary,
            {"flags": safety.flags, "is_opt_out": safety.is_opt_out, "escalate": safety.requires_human_escalation},
        )
        return state

    def route_after_safety(state: LeadWorkflowState) -> str:
        if state.get("error_message"):
            return "handle_failure"
        safety = state["safety"]
        if safety.is_opt_out or state.get("already_opted_out"):
            return "decide_route"
        if safety.requires_human_escalation or state.get("dedup_action") == "conflict_review":
            return "decide_route"
        return "extract_qualification"

    def extract_qualification(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        n = state["normalized"]
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        if lead.status == "NEW":
            _safe_transition(db, lead, "QUALIFYING", state["trace_id"], reason="Started AI qualification.")
        elif lead.status in {"AWAITING_REPLY", "FOLLOWUP_SCHEDULED", "FOLLOWUP_SENT", "NURTURE", "PARKED", "BOOKING_IN_PROGRESS"}:
            _safe_transition(db, lead, "QUALIFYING", state["trace_id"], reason="Resumed qualification with new customer message.")

        variables = {
            "channel": n.source,
            "event_type": n.event_type,
            "sender_name": lead.name or n.sender_name or "",
            "company": lead.company or n.company or "",
            "email": lead.email or n.email or "",
            "phone": lead.phone or n.phone or "",
            "requested_service": n.requested_service or lead.service_category or "",
            "raw_budget": n.raw_budget or "",
            "raw_timeline": n.raw_timeline or "",
            "message": n.message,
            "conversation_context": state.get("conversation_context", "None"),
        }
        outcome = qualifier.qualify(
            prompt_variables=variables,
            prompt_version=state.get("prompt_version"),
        )
        state["qualification"] = outcome
        step_status = "OK" if outcome.validation_status == "VALID" else "WARN" if outcome.validation_status == "REPAIRED" else "ERROR"
        _append_step(
            state,
            "ExtractQualification",
            step_status,
            t0,
            f"Provider={outcome.provider} ({outcome.model_name}), prompt={outcome.prompt_version}, status={outcome.validation_status}.",
            {
                "provider": outcome.provider,
                "model": outcome.model_name,
                "prompt_version": outcome.prompt_version,
                "repair_attempts": outcome.repair_attempts,
                "cache_hit": outcome.cache_hit,
                "llm_latency_ms": outcome.latency_ms,
            },
        )
        return state

    def validate_extraction(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        outcome = state["qualification"]
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        merged = _merge_with_existing_lead(outcome.extraction, lead, state["normalized"])

        # Combine deterministic safety flags with LLM safety flags
        det_flags = list(state["safety"].flags)
        combined_flags = list(dict.fromkeys(det_flags + list(merged.safety_flags)))
        merged = merged.model_copy(update={"safety_flags": combined_flags})
        # Re-evaluate safety object with combined flags
        state["safety"] = inspect_inbound_safety(state["normalized"].message, llm_flags=merged.safety_flags)
        state["merged_extraction"] = merged

        if outcome.validation_status == "FALLBACK":
            state["error_category"] = "schema_validation"
            state["error_message"] = "; ".join(outcome.errors) or "Structured extraction fell back."
            enqueue_failed_job(
                db,
                trace_id=state["trace_id"],
                lead_id=lead.id,
                inbound_event_id=state["inbound_event_id"],
                error_category="schema_validation",
                failed_step="ValidateExtraction",
                error_message=state["error_message"],
                payload_snapshot={"source": state["normalized"].source, "prompt_version": outcome.prompt_version},
                idempotency_key=f"qual_fail:{state['inbound_event_id']}",
            )
            _append_step(state, "ValidateExtraction", "ERROR", t0, "Extraction validation failed; queued for recovery & human review.")
        else:
            _append_step(
                state,
                "ValidateExtraction",
                "WARN" if outcome.repair_attempts > 0 else "OK",
                t0,
                f"Pydantic schema validated ({outcome.validation_status}, repairs={outcome.repair_attempts}).",
            )
        return state

    def detect_missing_information(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        ext = state["merged_extraction"]
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        missing: list[str] = []
        if not ext.is_spam_or_irrelevant and not ext.is_student_or_academic and not state["safety"].is_opt_out and not state["safety"].requires_human_escalation:
            if not ext.business_need and not ext.service_category:
                missing.append("business_need")
            if ext.budget_min is None and ext.budget_max is None:
                missing.append("budget")
            if ext.timeline_days is None:
                missing.append("timeline")
            if ext.decision_maker is None:
                missing.append("decision_maker")
            if not (ext.contact_email or lead.email or ext.contact_phone or lead.phone):
                missing.append("contact")
        state["missing_fields"] = missing
        _append_step(
            state,
            "DetectMissingInformation",
            "OK",
            t0,
            f"Missing routing-critical fields: {', '.join(missing) if missing else 'none'}.",
            {"missing_fields": missing},
        )
        return state

    def generate_clarification(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        ext = state["merged_extraction"]
        missing = state["missing_fields"]
        max_q = int(state["policy"].get("max_clarification_questions", 2))
        questions: list[str] = []
        if missing and not ext.is_spam_or_irrelevant and not ext.is_student_or_academic and not state["safety"].requires_human_escalation and not state["safety"].is_opt_out:
            # Prefer LLM questions that are genuinely relevant and non-repetitive, fallback to deterministic bank
            bank = {
                "business_need": "Which business process or product would you like to build or improve?",
                "budget": "What budget range have you planned for this project?",
                "timeline": "When would you like the project to go live?",
                "decision_maker": "Will you be involved in approving the project?",
            }
            for q in ext.clarifying_questions:
                if q and q not in questions:
                    questions.append(q)
            if not questions:
                for field_name in ["business_need", "budget", "timeline", "decision_maker"]:
                    if field_name in missing:
                        questions.append(bank[field_name])
                    if len(questions) >= max_q:
                        break
        state["clarifying_questions"] = questions[:max_q]
        _append_step(
            state,
            "GenerateClarification",
            "OK" if state["clarifying_questions"] else "SKIPPED",
            t0,
            f"Prepared {len(state['clarifying_questions'])} clarifying question(s).",
        )
        return state

    def persist_qualification(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        outcome = state["qualification"]
        ext = state["merged_extraction"]

        # Persist non-null extracted fields onto canonical lead
        lead.name = lead.name or ext.name
        lead.company = lead.company or ext.company
        lead.location = lead.location or ext.location
        lead.email = lead.email or ext.contact_email
        lead.phone = lead.phone or ext.contact_phone
        lead.business_need = ext.business_need or lead.business_need
        lead.service_category = ext.service_category or lead.service_category
        if ext.budget_min is not None:
            lead.budget_min = ext.budget_min
        if ext.budget_max is not None:
            lead.budget_max = ext.budget_max
        if ext.currency:
            lead.currency = ext.currency
        if ext.timeline_days is not None:
            lead.timeline_days = ext.timeline_days
        if ext.decision_maker is not None:
            lead.decision_maker = ext.decision_maker
        if ext.purchase_intent:
            lead.purchase_intent = ext.purchase_intent
        if ext.urgency:
            lead.urgency = ext.urgency
        if ext.language:
            lead.language = ext.language
        lead.extracted_data = ext.model_dump()
        lead.missing_fields = state["missing_fields"]
        lead.evidence = [e.model_dump() for e in ext.evidence]
        lead.safety_flags = list(ext.safety_flags)

        db.add(
            QualificationResult(
                lead_id=lead.id,
                inbound_event_id=state["inbound_event_id"],
                provider=outcome.provider,
                model_name=outcome.model_name,
                prompt_version=outcome.prompt_version,
                prompt_hash=outcome.prompt_hash,
                extracted_json=ext.model_dump(),
                evidence=[e.model_dump() for e in ext.evidence],
                missing_fields=state["missing_fields"],
                safety_flags=list(ext.safety_flags),
                clarifying_questions=state["clarifying_questions"],
                contradictions=list(ext.contradictions),
                extraction_confidence=ext.extraction_confidence,
                repair_attempts=outcome.repair_attempts,
                validation_status=outcome.validation_status,
                latency_ms=outcome.latency_ms,
                input_tokens=outcome.input_tokens,
                output_tokens=outcome.output_tokens,
                estimated_cost_usd=outcome.estimated_cost_usd,
                cache_hit=outcome.cache_hit,
            )
        )
        db.flush()
        _append_step(state, "PersistQualification", "OK", t0, "Stored qualification result in CRM.")
        return state

    def calculate_score_node(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        outcome = state["qualification"]
        policy = state["policy"]

        scoring = calculate_score(
            state["merged_extraction"],
            email=lead.email,
            phone=lead.phone,
            instagram_id=lead.instagram_id,
            validation_status=outcome.validation_status,
            repair_attempts=outcome.repair_attempts,
            hot_threshold=int(policy.get("score_hot_threshold", 75)),
            warm_threshold=int(policy.get("score_warm_threshold", 45)),
        )
        state["scoring"] = scoring

        lead.score = scoring.score
        lead.classification = scoring.classification
        lead.confidence = scoring.confidence
        lead.scoring_signals = scoring.signals
        lead.score_reason = scoring.reason
        lead.confidence_breakdown = scoring.confidence_breakdown

        db.add(
            LeadScore(
                lead_id=lead.id,
                score=scoring.score,
                classification=scoring.classification,
                confidence=scoring.confidence,
                signals=scoring.signals,
                confidence_breakdown=scoring.confidence_breakdown,
                reason=scoring.reason,
                rubric_version=scoring.rubric_version,
            )
        )
        if lead.status == "QUALIFYING":
            _safe_transition(db, lead, "SCORED", state["trace_id"], reason=f"Scored {scoring.score}/100 ({scoring.classification}).")
        _append_step(
            state,
            "CalculateScore",
            "OK",
            t0,
            f"Deterministic score={scoring.score}/100 ({scoring.classification}).",
            {"signals": scoring.signals},
        )
        return state

    def assess_confidence(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        scoring = state["scoring"]
        low_thresh = float(state["policy"].get("confidence_low_threshold", 0.65))
        low = scoring.confidence < low_thresh
        _append_step(
            state,
            "AssessConfidence",
            "WARN" if low else "OK",
            t0,
            f"Heuristic confidence={scoring.confidence:.2f} (threshold={low_thresh:.2f}).",
            {"breakdown": scoring.confidence_breakdown},
        )
        return state

    def decide_route(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        safety = state["safety"]
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        low_thresh = float(state["policy"].get("confidence_low_threshold", 0.65))

        # Priority 1: Opt-out suppression across channels
        if safety.is_opt_out or state.get("already_opted_out"):
            state["route"] = "OPT_OUT"
            state["route_reason"] = (
                "Lead requested opt-out; future automated outreach permanently suppressed."
                if safety.is_opt_out
                else "Lead previously opted out; automated outreach remains suppressed."
            )
        # Priority 2: Sensitive / human request / identity conflict
        elif safety.requires_human_escalation or state.get("dedup_action") == "conflict_review":
            state["route"] = "HUMAN_REVIEW"
            if state.get("dedup_action") == "conflict_review":
                state["route_reason"] = state.get("conflict_details") or "Conflicting identity identifiers require human review."
            else:
                state["route_reason"] = f"Immediate human escalation triggered by: {', '.join(safety.flags)}."
        # Priority 3: Model/schema failure fallback
        elif state.get("qualification") and state["qualification"].validation_status == "FALLBACK":
            state["route"] = "HUMAN_REVIEW"
            state["route_reason"] = "Structured extraction failed after bounded repair retries; routed to human review."
        else:
            scoring = state["scoring"]
            ext = state["merged_extraction"]
            # Priority 4: Contradictions or low confidence (when not clearly spam/student/explicit browsing)
            is_clear_exploratory_cold = (
                scoring.classification == "COLD"
                and ext.purchase_intent == "low"
                and ext.urgency == "exploratory"
                and not ext.contradictions
                and "prompt_injection" not in ext.safety_flags
            )
            if ext.contradictions or (
                scoring.confidence < low_thresh
                and not ext.is_spam_or_irrelevant
                and not ext.is_student_or_academic
                and not is_clear_exploratory_cold
            ):
                # Hot-lead recall protection: ask clarifying Qs once for high-intent buyers missing budget/timeline
                if is_hot_potential_missing_budget(ext) and lead.clarification_cycles == 0 and not ext.contradictions and state.get("clarifying_questions"):
                    state["route"] = "CLARIFY"
                    state["route_reason"] = "High-intent enquiry missing budget/timeline; clarifying to protect Hot-lead recall."
                else:
                    state["route"] = "HUMAN_REVIEW"
                    state["route_reason"] = (
                        f"Contradictory enquiry details ({'; '.join(ext.contradictions)})."
                        if ext.contradictions
                        else f"Confidence ({scoring.confidence:.2f}) below threshold ({low_thresh:.2f})."
                    )
            # Priority 5: Clarify once if high-potential buyer is missing budget or timeline
            elif is_hot_potential_missing_budget(ext) and lead.clarification_cycles == 0 and state.get("clarifying_questions"):
                state["route"] = "CLARIFY"
                state["route_reason"] = "Potential high-value lead missing budget/timeline; requesting 1–2 clarifications before booking."
            # Priority 6: Hot lead -> Booking conversation
            elif scoring.classification == "HOT":
                state["route"] = "BOOKING"
                state["route_reason"] = f"HOT lead ({scoring.score}/100) — starting consultation booking."
            # Priority 7: Warm lead -> Personalized follow-up
            elif scoring.classification == "WARM":
                state["route"] = "FOLLOWUP"
                state["route_reason"] = f"WARM lead ({scoring.score}/100) — sending personalized follow-up."
            # Priority 8: Cold lead -> Park spam/student/irrelevant/exploratory; low-touch nurture for genuine cold enquiries
            elif ext.is_spam_or_irrelevant or ext.is_student_or_academic or is_clear_exploratory_cold or scoring.score < 20:
                state["route"] = "PARK"
                state["route_reason"] = f"COLD lead ({scoring.score}/100) — parked without aggressive outreach."
            else:
                state["route"] = "NURTURE"
                state["route_reason"] = f"COLD exploratory enquiry ({scoring.score}/100) — low-touch nurture."

        _append_step(
            state,
            "DecideRoute",
            "OK",
            t0,
            f"Route selected: {state['route']} — {state['route_reason']}",
        )
        return state

    def select_action_node(state: LeadWorkflowState) -> str:
        route = state["route"]
        if route == "BOOKING":
            return "start_booking"
        if route in {"FOLLOWUP", "CLARIFY", "NURTURE", "PARK", "OPT_OUT"}:
            return "schedule_followup"
        if route == "HUMAN_REVIEW":
            return "create_handover"
        return "handle_failure"

    def start_booking_conversation(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        conv = db.get(Conversation, state["conversation_id"])
        assert conv is not None
        ext = state["merged_extraction"]

        try:
            slots = calendar_adapter.get_available_slots(
                db, timezone_name=settings.default_timezone, count=3
            )
            body = render_booking_invite_message(
                name=lead.name,
                business_need=lead.business_need,
                service_category=lead.service_category or ext.service_category,
                slots=slots,
                timezone=settings.default_timezone,
                platform="Google Meet",
                calendar_mode=calendar_adapter.mode,
            )
            conv.offered_slots = [
                {
                    "index": s.index,
                    "start_utc": s.start_utc.isoformat(),
                    "end_utc": s.end_utc.isoformat(),
                    "timezone": s.timezone,
                    "label": s.label,
                    "slot_key": s.slot_key,
                }
                for s in slots
            ]
            conv.awaiting_type = "booking_slot"
            conv.state_snapshot = {
                "last_route": "BOOKING",
                "score": lead.score,
                "classification": lead.classification,
            }
            delivery = _dispatch_message(
                db,
                lead=lead,
                conversation=conv,
                delivery_adapter=delivery_adapter,
                template_name="hot_booking_invite",
                body=body,
                is_proactive=False,
                policy=state["policy"],
                trace_id=state["trace_id"],
                idempotency_key=f"out:{state['inbound_event_id']}:hot_booking_invite",
                meta={"calendar_mode": calendar_adapter.mode, "offered_slot_count": len(slots)},
            )
            state["generated_message"] = body
            state["delivery_status"] = delivery
            _safe_transition(db, lead, "BOOKING_IN_PROGRESS", state["trace_id"], reason="Offered consultation slots to HOT lead.")
            _append_step(
                state,
                "StartBookingConversation",
                "OK" if delivery in {"SIMULATED", "SENT"} else "WARN",
                t0,
                f"Offered {len(slots)} {calendar_adapter.mode} slots (delivery={delivery}).",
            )
        except Exception as exc:
            enqueue_failed_job(
                db,
                trace_id=state["trace_id"],
                lead_id=lead.id,
                error_category="calendar_failure",
                failed_step="StartBookingConversation",
                error_message=str(exc),
                idempotency_key=f"cal_fail:{state['inbound_event_id']}",
            )
            state["route"] = "HUMAN_REVIEW"
            state["error_message"] = str(exc)
            _append_step(state, "StartBookingConversation", "ERROR", t0, f"Calendar error: {exc}")
        return state

    def schedule_followup(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        from datetime import timedelta

        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        conv = db.get(Conversation, state["conversation_id"])
        assert conv is not None
        route = state["route"]
        now = utc_now()

        if route == "OPT_OUT":
            was_opted_out = bool(lead.opted_out)
            lead.opted_out = True
            lead.opt_out_at = lead.opt_out_at or now
            lead.consent_status = "DENIED"
            lead.next_followup_at = None
            cancelled = _cancel_pending_followups(db, lead.id, "Cancelled due to opt-out.")
            conv.awaiting_type = "none"
            conv.state = "CLOSED"
            if lead.status != "OPTED_OUT":
                _safe_transition(db, lead, "OPTED_OUT", state["trace_id"], reason="Opt-out enforced immediately across channels.")
            if not was_opted_out:
                body = render_opt_out_confirmation()
                delivery = _dispatch_message(
                    db,
                    lead=lead,
                    conversation=conv,
                    delivery_adapter=delivery_adapter,
                    template_name="opt_out_confirmation",
                    body=body,
                    is_proactive=False,
                    policy=state["policy"],
                    trace_id=state["trace_id"],
                    idempotency_key=f"out:{state['inbound_event_id']}:opt_out_ack",
                )
                state["generated_message"] = body
                state["delivery_status"] = delivery
            else:
                state["generated_message"] = None
                state["delivery_status"] = "SUPPRESSED"
            _append_step(state, "ScheduleFollowup", "OK", t0, f"Opt-out enforced; cancelled {cancelled} scheduled follow-up(s).")
            return state

        if route == "CLARIFY":
            questions = state.get("clarifying_questions") or [
                "What budget range and timeline have you planned for this project?"
            ]
            body = render_clarification_message(
                name=lead.name,
                business_need=lead.business_need,
                service_category=lead.service_category,
                questions=questions,
            )
            delivery = _dispatch_message(
                db,
                lead=lead,
                conversation=conv,
                delivery_adapter=delivery_adapter,
                template_name="clarification",
                body=body,
                is_proactive=False,
                policy=state["policy"],
                trace_id=state["trace_id"],
                idempotency_key=f"out:{state['inbound_event_id']}:clarification",
            )
            lead.clarification_cycles += 1
            conv.pending_questions = questions
            conv.awaiting_type = "clarification"
            timeout_h = int(state["policy"].get("clarification_timeout_hours", 24))
            due_at = now + timedelta(hours=timeout_h)
            lead.next_followup_at = due_at
            db.add(
                FollowupJob(
                    lead_id=lead.id,
                    conversation_id=conv.id,
                    job_type="clarification_timeout",
                    template_name="warm_followup",
                    payload={"reason": "No reply to clarifying question; score conservatively."},
                    idempotency_key=f"job:{lead.id}:clarify_timeout:{lead.clarification_cycles}",
                    scheduled_for=due_at,
                    status="SCHEDULED",
                )
            )
            _safe_transition(db, lead, "AWAITING_REPLY", state["trace_id"], reason="Asked clarifying question(s); timeout scheduled.")
            state["generated_message"] = body
            state["delivery_status"] = delivery
            _append_step(state, "ScheduleFollowup", "OK", t0, f"Sent {len(questions)} clarifying question(s); timeout in {timeout_h}h.")
            return state

        if route == "FOLLOWUP":
            body = render_warm_followup_message(
                name=lead.name,
                business_need=lead.business_need,
                service_category=lead.service_category,
                missing_fields=state.get("missing_fields") or [],
            )
            delivery = _dispatch_message(
                db,
                lead=lead,
                conversation=conv,
                delivery_adapter=delivery_adapter,
                template_name="warm_followup",
                body=body,
                is_proactive=True,
                policy=state["policy"],
                trace_id=state["trace_id"],
                idempotency_key=f"out:{state['inbound_event_id']}:warm_followup",
            )
            interval_h = max(24, int(state["policy"].get("min_followup_interval_hours", 24)))
            due_at = now + timedelta(hours=interval_h)
            lead.next_followup_at = due_at if delivery in {"SIMULATED", "SENT"} else None
            if delivery in {"SIMULATED", "SENT"} and not lead.opted_out:
                db.add(
                    FollowupJob(
                        lead_id=lead.id,
                        conversation_id=conv.id,
                        job_type="warm_reminder",
                        template_name="warm_followup",
                        payload={"service_category": lead.service_category},
                        idempotency_key=f"job:{state['inbound_event_id']}:warm_reminder",
                        scheduled_for=due_at,
                        status="SCHEDULED",
                    )
                )
            _safe_transition(
                db,
                lead,
                "FOLLOWUP_SENT" if delivery in {"SIMULATED", "SENT"} else "FOLLOWUP_SCHEDULED",
                state["trace_id"],
                reason=f"Warm follow-up processed (delivery={delivery}).",
            )
            state["generated_message"] = body
            state["delivery_status"] = delivery
            _append_step(state, "ScheduleFollowup", "OK" if delivery != "FAILED" else "ERROR", t0, f"Warm follow-up {delivery}; reminder scheduled in {interval_h}h.")
            return state

        if route == "NURTURE":
            body = render_cold_nurture_message(
                name=lead.name,
                business_need=lead.business_need,
                service_category=lead.service_category,
            )
            delivery = _dispatch_message(
                db,
                lead=lead,
                conversation=conv,
                delivery_adapter=delivery_adapter,
                template_name="cold_nurture",
                body=body,
                is_proactive=True,
                policy=state["policy"],
                trace_id=state["trace_id"],
                idempotency_key=f"out:{state['inbound_event_id']}:cold_nurture",
            )
            _safe_transition(db, lead, "NURTURE", state["trace_id"], reason="Low-touch nurture sent for exploratory cold lead.")
            state["generated_message"] = body
            state["delivery_status"] = delivery
            _append_step(state, "ScheduleFollowup", "OK", t0, f"Cold low-touch nurture {delivery}.")
            return state

        # PARK
        _cancel_pending_followups(db, lead.id, "Lead parked as spam/academic/irrelevant.")
        lead.next_followup_at = None
        conv.awaiting_type = "none"
        _safe_transition(db, lead, "PARKED", state["trace_id"], reason=state.get("route_reason", "Parked without outreach."))
        state["generated_message"] = None
        state["delivery_status"] = "SKIPPED"
        _append_step(state, "ScheduleFollowup", "OK", t0, "Lead parked; zero automated outreach sent.")
        return state

    def create_handover(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        lead = db.get(Lead, state["lead_id"])
        assert lead is not None
        conv = db.get(Conversation, state["conversation_id"])
        assert conv is not None
        safety = state["safety"]

        _cancel_pending_followups(db, lead.id, "Paused due to human review escalation.")
        conv.awaiting_type = "none"

        if state.get("dedup_action") == "conflict_review":
            category = "identity_conflict"
            priority = "HIGH"
            rec_action = "Verify whether these enquiries belong to the same person and merge or keep separate."
        elif state.get("qualification") and state["qualification"].validation_status == "FALLBACK":
            category = "model_failure"
            priority = "HIGH"
            rec_action = "Manually qualify this enquiry and inspect the linked Error Queue entry."
        elif safety.requires_human_escalation:
            category = safety.escalation_category or "sensitive"
            priority = safety.escalation_priority
            rec_action = "Respond personally with empathy. Do NOT re-enable automated sales sequences until resolved."
        elif state.get("merged_extraction") and state["merged_extraction"].contradictions:
            category = "contradiction"
            priority = "MEDIUM"
            rec_action = "Clarify the conflicting budget/timeline/scope details directly with the lead."
        else:
            category = "low_confidence"
            priority = "MEDIUM"
            rec_action = "Review extracted fields, correct any misreads, and choose Booking, Follow-up, or Park."

        handover = HumanHandover(
            lead_id=lead.id,
            priority=priority,
            category=category,
            escalation_reason=state.get("route_reason", "Escalated for human review."),
            recommended_next_action=rec_action,
            snapshot={
                "name": lead.name,
                "sources": lead.sources,
                "original_message": state["normalized"].message,
                "extracted_data": lead.extracted_data,
                "missing_fields": lead.missing_fields,
                "score": lead.score,
                "classification": lead.classification,
                "confidence": lead.confidence,
                "safety_flags": safety.flags,
            },
            status="OPEN",
            assigned_owner=lead.assigned_owner,
        )
        db.add(handover)
        db.flush()
        state["handover_id"] = handover.id

        _safe_transition(db, lead, "HUMAN_REVIEW", state["trace_id"], reason=state.get("route_reason", "Human review created."))

        if not lead.opted_out:
            body = render_human_escalation_ack(name=lead.name)
            delivery = _dispatch_message(
                db,
                lead=lead,
                conversation=conv,
                delivery_adapter=delivery_adapter,
                template_name="human_escalation_ack",
                body=body,
                is_proactive=False,
                policy=state["policy"],
                trace_id=state["trace_id"],
                idempotency_key=f"out:{state['inbound_event_id']}:human_ack",
            )
            state["generated_message"] = body
            state["delivery_status"] = delivery
        else:
            state["delivery_status"] = "SUPPRESSED"

        _append_step(
            state,
            "CreateHumanHandover",
            "OK",
            t0,
            f"Created {priority} handover ({category}, id={handover.id[:8]}).",
            {"handover_id": handover.id, "priority": priority, "category": category},
        )
        return state

    def handle_failure(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        err = state.get("error_message") or "Unknown workflow error."
        enqueue_failed_job(
            db,
            trace_id=state["trace_id"],
            lead_id=state.get("lead_id"),
            inbound_event_id=state.get("inbound_event_id"),
            error_category=state.get("error_category") or "workflow_error",
            failed_step="HandleFailure",
            error_message=err,
            idempotency_key=f"wf_fail:{state['inbound_event_id']}",
        )
        lead = db.get(Lead, state["lead_id"]) if state.get("lead_id") else None
        if lead is not None and lead.status != "FAILED":
            _safe_transition(db, lead, "FAILED", state["trace_id"], reason=err)
        state["route"] = "FAILED"
        state["route_reason"] = err
        _append_step(state, "HandleFailure", "ERROR", t0, err)
        return state

    def record_audit_event(state: LeadWorkflowState) -> LeadWorkflowState:
        t0 = time.perf_counter()
        qual = state.get("qualification")
        scoring = state.get("scoring")
        n = state["normalized"]
        model_id = f"{qual.provider}:{qual.model_name}" if qual else "deterministic:safety-gate"
        prompt_ver = qual.prompt_version if qual else "n/a"

        # Record concise trace audit record for the run
        record_audit_log(
            db,
            trace_id=state["trace_id"],
            lead_id=state.get("lead_id"),
            workflow_node="RecordAuditEvent",
            action=f"route:{state.get('route', 'UNKNOWN')}",
            sanitized_input={
                "source": n.source,
                "event_type": n.event_type,
                "event_id": n.external_event_id,
                "email": n.email,
                "phone": n.phone,
                "message_preview": n.message[:280],
            },
            validated_output=qual.extraction.model_dump() if qual else {"safety_flags": state["safety"].flags if "safety" in state else []},
            model_identifier=model_id,
            prompt_version=prompt_ver,
            decision=state.get("route"),
            scoring_signals=scoring.signals if scoring else {},
            outcome="ERROR" if state.get("route") == "FAILED" else "OK",
            duration_ms=sum(s.get("duration_ms", 0.0) for s in state.get("steps") or []),
        )
        event_row = db.get(InboundEvent, state["inbound_event_id"])
        if event_row is not None:
            event_row.processing_status = "FAILED" if state.get("route") == "FAILED" else "PROCESSED"
            event_row.processed_at = utc_now()
            if state.get("error_message"):
                event_row.error_message = state["error_message"][:500]
        _append_step(state, "RecordAuditEvent", "OK", t0, f"Audit trace {state['trace_id'][:8]} persisted.")
        return state

    graph = StateGraph(LeadWorkflowState)
    graph.add_node("receive_lead", receive_lead)
    graph.add_node("validate_payload", validate_payload)
    graph.add_node("normalize_lead", normalize_lead)
    graph.add_node("resolve_identity", resolve_identity)
    graph.add_node("check_consent", check_consent)
    graph.add_node("detect_sensitive_content", detect_sensitive_content)
    graph.add_node("extract_qualification", extract_qualification)
    graph.add_node("validate_extraction", validate_extraction)
    graph.add_node("detect_missing_information", detect_missing_information)
    graph.add_node("generate_clarification", generate_clarification)
    graph.add_node("persist_qualification", persist_qualification)
    graph.add_node("calculate_score", calculate_score_node)
    graph.add_node("assess_confidence", assess_confidence)
    graph.add_node("decide_route", decide_route)
    graph.add_node("start_booking", start_booking_conversation)
    graph.add_node("schedule_followup", schedule_followup)
    graph.add_node("create_handover", create_handover)
    graph.add_node("handle_failure", handle_failure)
    graph.add_node("record_audit_event", record_audit_event)

    graph.add_edge(START, "receive_lead")
    graph.add_edge("receive_lead", "validate_payload")
    graph.add_edge("validate_payload", "normalize_lead")
    graph.add_edge("normalize_lead", "resolve_identity")
    graph.add_edge("resolve_identity", "check_consent")
    graph.add_edge("check_consent", "detect_sensitive_content")

    graph.add_conditional_edges(
        "detect_sensitive_content",
        route_after_safety,
        {
            "extract_qualification": "extract_qualification",
            "decide_route": "decide_route",
            "handle_failure": "handle_failure",
        },
    )
    graph.add_edge("extract_qualification", "validate_extraction")
    graph.add_edge("validate_extraction", "detect_missing_information")
    graph.add_edge("detect_missing_information", "generate_clarification")
    graph.add_edge("generate_clarification", "persist_qualification")
    graph.add_edge("persist_qualification", "calculate_score")
    graph.add_edge("calculate_score", "assess_confidence")
    graph.add_edge("assess_confidence", "decide_route")

    graph.add_conditional_edges(
        "decide_route",
        select_action_node,
        {
            "start_booking": "start_booking",
            "schedule_followup": "schedule_followup",
            "create_handover": "create_handover",
            "handle_failure": "handle_failure",
        },
    )
    graph.add_edge("start_booking", "record_audit_event")
    graph.add_edge("schedule_followup", "record_audit_event")
    graph.add_edge("create_handover", "record_audit_event")
    graph.add_edge("handle_failure", "record_audit_event")
    graph.add_edge("record_audit_event", END)

    return graph.compile()
