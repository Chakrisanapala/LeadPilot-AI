"""Persisted runtime non-secret settings layered on top of `.env` defaults."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import AppSetting

EDITABLE_KEYS = {
    "score_hot_threshold",
    "score_warm_threshold",
    "confidence_low_threshold",
    "max_proactive_followups_per_7_days",
    "min_followup_interval_hours",
    "max_clarification_questions",
    "clarification_timeout_hours",
    "active_prompt_version",
}


def get_effective_runtime_policy(db: Session) -> dict[str, Any]:
    cfg = get_settings()
    policy: dict[str, Any] = {
        "score_hot_threshold": cfg.score_hot_threshold,
        "score_warm_threshold": cfg.score_warm_threshold,
        "confidence_low_threshold": cfg.confidence_low_threshold,
        "max_proactive_followups_per_7_days": cfg.max_proactive_followups_per_7_days,
        "min_followup_interval_hours": cfg.min_followup_interval_hours,
        "max_clarification_questions": cfg.max_clarification_questions,
        "clarification_timeout_hours": cfg.clarification_timeout_hours,
        "active_prompt_version": cfg.active_prompt_version,
    }
    rows = db.query(AppSetting).all()
    for row in rows:
        if row.key in EDITABLE_KEYS:
            policy[row.key] = row.value
    return policy


def update_runtime_policy(db: Session, updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if key not in EDITABLE_KEYS or value is None:
            continue
        row = db.get(AppSetting, key)
        if row is None:
            row = AppSetting(key=key, value=value, description=f"Persisted policy: {key}")
            db.add(row)
        else:
            row.value = value
    db.commit()
    return get_effective_runtime_policy(db)
