"""PII and secret masking helpers for safe logging and audit display."""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])([A-Za-z0-9._%+-]*)(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s\-()]{7,16}\d)(?!\w)")
SECRET_KEY_RE = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|AQ\.[0-9A-Za-z\-_.]{16,}|sk-[0-9A-Za-z\-_]{16,}|Bearer\s+[0-9A-Za-z\-_.=]+)")

SENSITIVE_FIELD_NAMES = {
    "api_key",
    "gemini_api_key",
    "admin_api_key",
    "authorization",
    "x-api-key",
    "secret",
    "password",
    "token",
    "langfuse_secret_key",
    "langchain_api_key",
}


def mask_email(value: str | None) -> str | None:
    if not value:
        return value
    return EMAIL_RE.sub(lambda m: f"{m.group(1)}***{m.group(3)}", value)


def mask_phone(value: str | None) -> str | None:
    if not value:
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) < 6:
        return "***"
    prefix = "+" if value.strip().startswith("+") else ""
    visible = digits[-4:]
    return f"{prefix}{'*' * max(len(digits) - 4, 4)}{visible}"


def mask_text(text: str) -> str:
    """Masks emails, phone numbers, and API-key patterns in arbitrary strings."""
    if not text:
        return text
    out = SECRET_KEY_RE.sub("[REDACTED_SECRET]", text)
    out = EMAIL_RE.sub(lambda m: f"{m.group(1)}***{m.group(3)}", out)

    def _mask_phone_match(match: re.Match[str]) -> str:
        raw = match.group(1)
        digits = re.sub(r"\D", "", raw)
        # Skip short years/prices/budgets that do not look like phone numbers (10-15 digits)
        if len(digits) < 10 or len(digits) > 15:
            return raw
        return mask_phone(raw) or raw

    return PHONE_RE.sub(_mask_phone_match, out)


def sanitize_for_log(data: Any) -> Any:
    """Recursively masks PII and redacts secret keys in dicts/lists/strings."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if key_lower in SENSITIVE_FIELD_NAMES:
                sanitized[k] = "[REDACTED]"
            elif key_lower in {"email", "contact_email"} and isinstance(v, str):
                sanitized[k] = mask_email(v)
            elif key_lower in {"phone", "contact_phone"} and isinstance(v, str):
                sanitized[k] = mask_phone(v)
            else:
                sanitized[k] = sanitize_for_log(v)
        return sanitized
    if isinstance(data, list):
        return [sanitize_for_log(item) for item in data]
    if isinstance(data, str):
        return mask_text(data)
    return data
