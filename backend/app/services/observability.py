"""Optional external observability hooks (Langfuse / LangSmith).

Local audit logging in `audit_logs` always works with zero external accounts.
External exports are strictly opt-in via environment variables.
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.utils.masking import sanitize_for_log

logger = get_logger(__name__)


def emit_trace_event(
    *,
    trace_id: str,
    name: str,
    metadata: dict[str, Any],
) -> bool:
    """Forwards a sanitized trace event if Langfuse or LangSmith is configured."""
    settings = get_settings()
    safe_meta = sanitize_for_log(metadata)

    if settings.langfuse_enabled and settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value():
        try:
            # Optional dependency; never blocks lead workflow if absent
            from langfuse import Langfuse  # type: ignore[import-not-found]

            client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key.get_secret_value(),
                host=settings.langfuse_host,
            )
            client.trace(id=trace_id, name=name, metadata=safe_meta)
            return True
        except Exception as exc:
            logger.warning("Langfuse trace export skipped", extra={"extra_data": {"error": str(exc)[:120]}})
            return False

    return False
