"""Authentication helpers for admin-facing and billable endpoints."""

from __future__ import annotations

import secrets

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings


def require_admin_access(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforces `X-API-Key` when `ADMIN_API_KEY` is configured or in production.

    In local development with `DEMO_MODE=true` and no `ADMIN_API_KEY`, requests
    are permitted so reviewers can run the dashboard locally out of the box.
    """
    configured_key = settings.admin_api_key.get_secret_value().strip()
    if not configured_key:
        if settings.app_env == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="ADMIN_API_KEY must be configured in production.",
            )
        return

    if not x_api_key or not secrets.compare_digest(x_api_key, configured_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-API-Key header.",
        )


def require_live_eval_allowed(
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_admin_access),
) -> None:
    """Prevents unauthorized or accidental billable live LLM evaluation runs."""
    if not settings.allow_live_eval_endpoint and settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live evaluation endpoint is disabled (ALLOW_LIVE_EVAL_ENDPOINT=false).",
        )
