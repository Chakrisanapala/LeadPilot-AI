"""Lead ingestion routes: Instagram webhook simulator, Website form, and Replies."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.schemas.api import IngestResponse
from app.schemas.lead import CustomerReplyPayload, InstagramWebhookPayload, WebsiteLeadPayload
from app.services.lead_pipeline import (
    LeadNotFoundError,
    handle_customer_reply,
    ingest_instagram_lead,
    ingest_website_lead,
)

router = APIRouter()


def _check_payload_size(request: Request) -> None:
    cfg = get_settings()
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > cfg.max_payload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Payload exceeds maximum allowed size ({cfg.max_payload_bytes} bytes).",
        )


@router.post("/webhooks/instagram", response_model=IngestResponse)
def webhook_instagram(
    payload: InstagramWebhookPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestResponse:
    """Simulated Instagram DM, comment, or lead-form webhook endpoint."""
    _check_payload_size(request)
    return ingest_instagram_lead(db, payload)


@router.post("/leads/website", response_model=IngestResponse)
def create_website_lead(
    payload: WebsiteLeadPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestResponse:
    """Public website enquiry form ingestion endpoint."""
    _check_payload_size(request)
    return ingest_website_lead(db, payload)


@router.post("/leads/{lead_id}/reply", response_model=IngestResponse)
def post_lead_reply(
    lead_id: str,
    payload: CustomerReplyPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestResponse:
    """Processes a customer reply and resumes the persisted workflow conversation."""
    _check_payload_size(request)
    try:
        return handle_customer_reply(db, lead_id, payload)
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
