"""Health, settings, scheduler, and error queue routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import require_admin_access
from app.database.models import FailedJob, FollowupJob, InboundEvent, Lead
from app.database.session import get_db, utc_now
from app.schemas.api import AdvanceClockRequest, SettingsUpdateRequest
from app.services.lead_pipeline import process_normalized_lead
from app.services.settings_service import get_effective_runtime_policy, update_runtime_policy
from app.workers.scheduler import advance_clock_and_process

router = APIRouter()


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = get_settings()
    db_ok = True
    db_error = None
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_error = str(exc)[:120]

    policy = get_effective_runtime_policy(db) if db_ok else {}
    effective_provider = cfg.effective_llm_provider
    return {
        "status": "ok" if db_ok else "degraded",
        "app_name": cfg.app_name,
        "environment": cfg.app_env,
        "demo_mode": cfg.demo_mode,
        "database": {
            "status": "connected" if db_ok else "unavailable",
            "dialect": "postgresql" if "postgres" in cfg.resolved_database_url else "sqlite",
            "error": db_error,
        },
        "llm": {
            "configured_provider": cfg.llm_provider,
            "effective_provider": effective_provider,
            "is_live_llm": effective_provider == "gemini",
            "model": cfg.gemini_model.strip() if effective_provider == "gemini" else "deterministic-dev-sim-v1",
            "api_key_configured": cfg.has_gemini_key,
            "fallback_reason": cfg.provider_fallback_reason,
            "active_prompt_version": policy.get("active_prompt_version", cfg.active_prompt_version),
        },
        "adapters": {
            "delivery": cfg.delivery_adapter,
            "calendar": cfg.calendar_adapter,
            "timezone": cfg.default_timezone,
        },
        "timestamp": utc_now().isoformat(),
    }


@router.get("/settings")
def get_settings_view(db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = get_settings()
    policy = get_effective_runtime_policy(db)
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    effective_provider = cfg.effective_llm_provider
    return {
        "provider": {
            "configured_provider": cfg.llm_provider,
            "effective_provider": effective_provider,
            "is_live_llm": effective_provider == "gemini",
            "model_name": cfg.gemini_model.strip() or "(not set)",
            "gemini_api_key_configured": cfg.has_gemini_key,
            "admin_api_key_configured": cfg.has_admin_key,
            "fallback_reason": cfg.provider_fallback_reason,
            "temperature": cfg.llm_temperature,
            "timeout_seconds": cfg.llm_timeout_seconds,
            "cache_enabled": cfg.llm_cache_enabled,
            "min_interval_seconds": cfg.llm_min_interval_seconds,
        },
        "infrastructure": {
            "database_dialect": "postgresql (Supabase/PG)" if "postgres" in cfg.resolved_database_url else "sqlite (local dev)",
            "database_connected": db_ok,
            "delivery_adapter": cfg.delivery_adapter,
            "calendar_adapter": cfg.calendar_adapter,
            "default_timezone": cfg.default_timezone,
            "demo_mode": cfg.demo_mode,
            "langfuse_enabled": cfg.langfuse_enabled,
        },
        "policy": policy,
    }


@router.patch("/settings", dependencies=[Depends(require_admin_access)])
def patch_settings(
    payload: SettingsUpdateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    current = get_effective_runtime_policy(db)
    new_hot = updates.get("score_hot_threshold", current["score_hot_threshold"])
    new_warm = updates.get("score_warm_threshold", current["score_warm_threshold"])
    if new_warm >= new_hot:
        raise HTTPException(
            status_code=400,
            detail="score_warm_threshold must be strictly lower than score_hot_threshold.",
        )
    policy = update_runtime_policy(db, updates)
    return {"policy": policy, "updated_keys": list(updates.keys())}


@router.post("/scheduler/advance", dependencies=[Depends(require_admin_access)])
def advance_scheduler_clock(
    payload: AdvanceClockRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    return advance_clock_and_process(db, hours=payload.hours)


@router.get("/errors")
def list_error_queue(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(FailedJob).order_by(FailedJob.created_at.desc())
    if status:
        stmt = stmt.where(FailedJob.resolution_status == status.upper())
    if category:
        stmt = stmt.where(FailedJob.error_category == category)
    rows = list(db.scalars(stmt.limit(200)).all())

    counts_raw = db.execute(
        select(FailedJob.resolution_status, func.count(FailedJob.id)).group_by(FailedJob.resolution_status)
    ).all()
    counts = {k: v for k, v in counts_raw}
    return {
        "counts": {
            "unresolved": counts.get("UNRESOLVED", 0),
            "recovered": counts.get("RECOVERED", 0),
            "ignored": counts.get("IGNORED", 0),
        },
        "items": [
            {
                "id": r.id,
                "trace_id": r.trace_id,
                "lead_id": r.lead_id,
                "inbound_event_id": r.inbound_event_id,
                "error_category": r.error_category,
                "failed_step": r.failed_step,
                "sanitized_error": r.sanitized_error,
                "retry_count": r.retry_count,
                "max_retries": r.max_retries,
                "resolution_status": r.resolution_status,
                "last_attempt_at": r.last_attempt_at,
                "created_at": r.created_at,
                "resolved_at": r.resolved_at,
            }
            for r in rows
        ],
    }


@router.post("/errors/{job_id}/retry", dependencies=[Depends(require_admin_access)])
def retry_failed_job(job_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(FailedJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Failed job not found.")
    if job.resolution_status == "RECOVERED":
        return {"id": job.id, "status": "RECOVERED", "message": "Job was already recovered (idempotent)."}
    if job.retry_count >= job.max_retries:
        raise HTTPException(status_code=409, detail="Maximum manual retry limit reached.")

    job.retry_count += 1
    job.last_attempt_at = utc_now()

    if job.inbound_event_id:
        ev = db.get(InboundEvent, job.inbound_event_id)
        if ev is not None and ev.normalized_payload and "source" in ev.normalized_payload:
            from app.schemas.lead import NormalizedLeadInput

            try:
                norm_data = dict(ev.normalized_payload)
                # Ensure unique retry event ID while preserving lead deduplication
                norm_data["external_event_id"] = f"{ev.external_event_id}:retry:{job.retry_count}"
                if isinstance(norm_data.get("event_timestamp"), str):
                    norm_data["event_timestamp"] = datetime.fromisoformat(norm_data["event_timestamp"])
                norm = NormalizedLeadInput.model_validate(norm_data)
                result = process_normalized_lead(db, norm, existing_lead_id=job.lead_id)
                if result.route != "FAILED":
                    job.resolution_status = "RECOVERED"
                    job.resolved_at = utc_now()
                    db.commit()
                    return {
                        "id": job.id,
                        "status": "RECOVERED",
                        "lead_id": result.lead_id,
                        "route": result.route,
                    }
            except Exception as exc:
                job.sanitized_error = f"Retry failed: {str(exc)[:300]}"
                db.commit()
                return {"id": job.id, "status": "UNRESOLVED", "error": job.sanitized_error}

    # Check if linked lead exists for non-event failures (e.g. delivery/calendar)
    if job.lead_id:
        lead = db.get(Lead, job.lead_id)
        if lead is not None and job.error_category == "delivery_failure":
            from app.workers.scheduler import run_due_followups

            job.resolution_status = "RECOVERED"
            job.resolved_at = utc_now()
            db.commit()
            run_due_followups(db)
            return {"id": job.id, "status": "RECOVERED", "message": "Marked recovered and flushed due follow-ups."}

    db.commit()
    return {"id": job.id, "status": job.resolution_status, "retry_count": job.retry_count}


@router.post("/errors/{job_id}/ignore", dependencies=[Depends(require_admin_access)])
def ignore_failed_job(job_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(FailedJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Failed job not found.")
    job.resolution_status = "IGNORED"
    job.resolved_at = utc_now()
    db.commit()
    return {"id": job.id, "status": "IGNORED"}


@router.get("/followups")
def list_followups(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = list(db.scalars(select(FollowupJob).order_by(FollowupJob.scheduled_for.asc()).limit(100)).all())
    return {
        "items": [
            {
                "id": r.id,
                "lead_id": r.lead_id,
                "job_type": r.job_type,
                "template_name": r.template_name,
                "scheduled_for": r.scheduled_for,
                "status": r.status,
                "retry_count": r.retry_count,
                "last_error": r.last_error,
            }
            for r in rows
        ]
    }
