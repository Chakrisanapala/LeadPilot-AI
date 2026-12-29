"""Unified lead ingestion and normalization schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InstagramWebhookPayload(BaseModel):
    """Simulated Instagram DM, comment, or lead-form submission payload."""

    model_config = ConfigDict(extra="ignore")

    event_id: str | None = Field(default=None, max_length=160)
    sender_id: str = Field(..., min_length=1, max_length=120)
    username: str | None = Field(default=None, max_length=120)
    event_type: Literal["direct_message", "comment", "lead_form"] = "direct_message"
    message: str = Field(..., min_length=1, max_length=8000)
    timestamp: datetime | None = None
    name: str | None = Field(default=None, max_length=180)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=160)


class WebsiteLeadPayload(BaseModel):
    """Public website enquiry form payload."""

    model_config = ConfigDict(extra="ignore")

    event_id: str | None = Field(default=None, max_length=160)
    name: str = Field(..., min_length=1, max_length=180)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=160)
    service_required: str | None = Field(default=None, max_length=120)
    budget: str | None = Field(default=None, max_length=120)
    timeline: str | None = Field(default=None, max_length=120)
    message: str = Field(..., min_length=1, max_length=8000)
    contact_consent: bool = False
    timestamp: datetime | None = None

    @field_validator("email", "phone", "company", "location", "service_required", "budget", "timeline", mode="before")
    @classmethod
    def _empty_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CustomerReplyPayload(BaseModel):
    """Simulated or live inbound reply from an existing lead."""

    event_id: str | None = Field(default=None, max_length=160)
    channel: Literal["instagram", "website", "email", "whatsapp_sim"] | None = None
    message: str = Field(..., min_length=1, max_length=8000)
    timestamp: datetime | None = None


class NormalizedLeadInput(BaseModel):
    """Single internal schema produced from either Instagram or website payloads."""

    source: Literal["instagram", "website"]
    event_type: str
    external_event_id: str
    is_fallback_event_id: bool = False
    payload_hash: str
    sender_name: str | None = None
    email: str | None = None
    phone: str | None = None
    instagram_id: str | None = None
    instagram_username: str | None = None
    company: str | None = None
    location: str | None = None
    requested_service: str | None = None
    raw_budget: str | None = None
    raw_timeline: str | None = None
    message: str
    contact_consent: str = "UNKNOWN"  # GRANTED | DENIED | UNKNOWN
    event_timestamp: datetime
    raw_payload: dict[str, Any] = Field(default_factory=dict)
