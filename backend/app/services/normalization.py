"""Multi-source payload normalization into the unified `NormalizedLeadInput` schema."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from app.database.session import ensure_utc, utc_now
from app.schemas.lead import (
    CustomerReplyPayload,
    InstagramWebhookPayload,
    NormalizedLeadInput,
    WebsiteLeadPayload,
)
from app.utils.parsing import (
    extract_email_from_text,
    extract_phone_from_text,
    normalize_email,
    normalize_phone,
)


def _compute_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _fallback_event_id(source: str, payload_hash: str) -> str:
    return f"auto_{source}_{payload_hash[:24]}"


def normalize_instagram_payload(payload: InstagramWebhookPayload) -> NormalizedLeadInput:
    raw = payload.model_dump(mode="json")
    # Hash content excluding transport-only nulls for deterministic fallback idempotency
    ts = ensure_utc(payload.timestamp) or utc_now()
    hash_material = {
        "source": "instagram",
        "event_type": payload.event_type,
        "sender_id": payload.sender_id.strip(),
        "message": payload.message.strip(),
        "timestamp": payload.timestamp.isoformat() if payload.timestamp else None,
        "email": normalize_email(payload.email),
        "phone": normalize_phone(payload.phone),
    }
    payload_hash = _compute_hash(hash_material)
    ext_id = (payload.event_id or "").strip()
    is_fallback = not bool(ext_id)
    if is_fallback:
        ext_id = _fallback_event_id("ig", payload_hash)

    email = normalize_email(payload.email) or extract_email_from_text(payload.message)
    phone = normalize_phone(payload.phone) or extract_phone_from_text(payload.message)

    return NormalizedLeadInput(
        source="instagram",
        event_type=payload.event_type,
        external_event_id=ext_id,
        is_fallback_event_id=is_fallback,
        payload_hash=payload_hash,
        sender_name=(payload.name or payload.username or None),
        email=email,
        phone=phone,
        instagram_id=payload.sender_id.strip(),
        instagram_username=(payload.username.strip().lstrip("@").lower() if payload.username else None),
        company=(payload.company.strip() if payload.company else None),
        location=(payload.location.strip() if payload.location else None),
        message=payload.message.strip(),
        contact_consent="UNKNOWN",
        event_timestamp=ts,
        raw_payload=raw,
    )


def normalize_website_payload(payload: WebsiteLeadPayload) -> NormalizedLeadInput:
    raw = payload.model_dump(mode="json")
    ts = ensure_utc(payload.timestamp) or utc_now()
    email = normalize_email(payload.email) or extract_email_from_text(payload.message)
    phone = normalize_phone(payload.phone) or extract_phone_from_text(payload.message)
    hash_material = {
        "source": "website",
        "name": payload.name.strip(),
        "email": email,
        "phone": phone,
        "message": payload.message.strip(),
        "timestamp": payload.timestamp.isoformat() if payload.timestamp else None,
        "service_required": payload.service_required,
        "budget": payload.budget,
        "timeline": payload.timeline,
    }
    payload_hash = _compute_hash(hash_material)
    ext_id = (payload.event_id or "").strip()
    is_fallback = not bool(ext_id)
    if is_fallback:
        ext_id = _fallback_event_id("web", payload_hash)

    consent = "GRANTED" if payload.contact_consent else "DENIED"

    return NormalizedLeadInput(
        source="website",
        event_type="form_submission",
        external_event_id=ext_id,
        is_fallback_event_id=is_fallback,
        payload_hash=payload_hash,
        sender_name=payload.name.strip(),
        email=email,
        phone=phone,
        company=(payload.company.strip() if payload.company else None),
        location=(payload.location.strip() if payload.location else None),
        requested_service=(payload.service_required.strip() if payload.service_required else None),
        raw_budget=(payload.budget.strip() if payload.budget else None),
        raw_timeline=(payload.timeline.strip() if payload.timeline else None),
        message=payload.message.strip(),
        contact_consent=consent,
        event_timestamp=ts,
        raw_payload=raw,
    )


def build_reply_event_id(lead_id: str, payload: CustomerReplyPayload) -> tuple[str, str]:
    raw_id = (payload.event_id or "").strip()
    h = _compute_hash(
        {
            "lead_id": lead_id,
            "message": payload.message.strip(),
            "timestamp": payload.timestamp.isoformat() if payload.timestamp else None,
        }
    )
    if raw_id:
        return raw_id, h
    # Include second-precision UTC fallback only if no timestamp? Better: if same message sent without event_id and no ts, use timestamp now to avoid blocking genuine "Yes" later, while explicit event_id guarantees replay idempotency.
    if payload.timestamp is not None:
        return f"auto_reply_{h[:24]}", h
    ts_token = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    return f"auto_reply_{lead_id[:8]}_{ts_token}", h
