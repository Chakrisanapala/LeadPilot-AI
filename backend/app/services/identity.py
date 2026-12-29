"""Person-level cross-channel deduplication & conflict detection.

Safety rules:
- Matches ONLY reliable normalized identifiers (email, phone, instagram_id).
- Never merges unrelated people merely because their display names match.
- Preserves existing sources, activity history, and opt-out/consent restrictions.
- Never overwrites existing non-null data with null/missing values.
- If identifiers match TWO different leads (identity conflict), keeps both
  separate and flags a HIGH-priority human review task.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Lead, LeadIdentity
from app.schemas.lead import NormalizedLeadInput


@dataclass
class IdentityResolution:
    lead: Lead
    action: str  # new_lead | merged | conflict_review
    matched_lead_ids: list[str] = field(default_factory=list)
    conflict_details: str | None = None


def _collect_reliable_identifiers(normalized: NormalizedLeadInput) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if normalized.email:
        pairs.append(("email", normalized.email.strip().lower()))
    if normalized.phone:
        pairs.append(("phone", normalized.phone.strip()))
    if normalized.instagram_id:
        pairs.append(("instagram_id", normalized.instagram_id.strip()))
    return pairs


def _merge_non_null(lead: Lead, normalized: NormalizedLeadInput) -> None:
    """Safely enriches an existing canonical lead without overwriting good data."""
    sources = list(lead.sources or [])
    if normalized.source not in sources:
        sources.append(normalized.source)
        lead.sources = sources

    if not lead.name and normalized.sender_name:
        lead.name = normalized.sender_name
    if not lead.email and normalized.email:
        lead.email = normalized.email
    if not lead.phone and normalized.phone:
        lead.phone = normalized.phone
    if not lead.instagram_id and normalized.instagram_id:
        lead.instagram_id = normalized.instagram_id
    if not lead.instagram_username and normalized.instagram_username:
        lead.instagram_username = normalized.instagram_username
    if not lead.company and normalized.company:
        lead.company = normalized.company
    if not lead.location and normalized.location:
        lead.location = normalized.location

    # Consent & opt-out preservation: opt-out ALWAYS wins; DENIED cannot be silently upgraded by UNKNOWN
    if not lead.opted_out:
        if normalized.contact_consent == "GRANTED" and lead.consent_status != "DENIED":
            lead.consent_status = "GRANTED"
        elif normalized.contact_consent == "DENIED":
            lead.consent_status = "DENIED"


def _attach_identities_safely(
    db: Session, lead: Lead, pairs: list[tuple[str, str]], source: str
) -> None:
    for id_type, id_value in pairs:
        exists = db.scalar(
            select(LeadIdentity).where(
                LeadIdentity.identity_type == id_type,
                LeadIdentity.identity_value == id_value,
            )
        )
        if exists is not None:
            continue
        nested = db.begin_nested()
        try:
            db.add(
                LeadIdentity(
                    lead_id=lead.id,
                    identity_type=id_type,
                    identity_value=id_value,
                    source=source,
                    verified=True,
                )
            )
            db.flush()
            nested.commit()
        except IntegrityError:
            nested.rollback()


def resolve_lead_identity(
    db: Session, normalized: NormalizedLeadInput, *, is_synthetic_demo: bool = False
) -> IdentityResolution:
    """Finds matching canonical lead, detects conflicts, or creates a new lead."""
    id_pairs = _collect_reliable_identifiers(normalized)

    matched_leads: dict[str, Lead] = {}
    matched_by: dict[str, list[str]] = {}

    for id_type, id_value in id_pairs:
        identity = db.scalar(
            select(LeadIdentity).where(
                LeadIdentity.identity_type == id_type,
                LeadIdentity.identity_value == id_value,
            )
        )
        if identity is not None:
            existing_lead = db.get(Lead, identity.lead_id)
            if existing_lead is not None:
                matched_leads[existing_lead.id] = existing_lead
                matched_by.setdefault(existing_lead.id, []).append(id_type)

    # Fallback check directly on Lead columns (covers leads created without identity row)
    if not matched_leads:
        if normalized.email:
            found = db.scalar(select(Lead).where(Lead.email == normalized.email))
            if found:
                matched_leads[found.id] = found
                matched_by.setdefault(found.id, []).append("email")
        if normalized.phone:
            found = db.scalar(select(Lead).where(Lead.phone == normalized.phone))
            if found:
                matched_leads[found.id] = found
                matched_by.setdefault(found.id, []).append("phone")
        if normalized.instagram_id:
            found = db.scalar(select(Lead).where(Lead.instagram_id == normalized.instagram_id))
            if found:
                matched_leads[found.id] = found
                matched_by.setdefault(found.id, []).append("instagram_id")

    # Case 1: Multiple distinct existing leads matched different identifiers -> CONFLICT!
    if len(matched_leads) > 1:
        conflict_ids = sorted(matched_leads.keys())
        conflict_desc = (
            f"Incoming {normalized.source} enquiry matched multiple distinct existing leads "
            f"({', '.join(f'{lid[:8]} via {matched_by[lid]}' for lid in conflict_ids)}). "
            "Automatic merge blocked for human review."
        )
        # Create a separate review-pending lead record WITHOUT registering conflicting unique identity rows
        new_lead = Lead(
            name=normalized.sender_name,
            primary_source=normalized.source,
            sources=[normalized.source],
            email=normalized.email,
            phone=normalized.phone,
            instagram_id=normalized.instagram_id,
            instagram_username=normalized.instagram_username,
            company=normalized.company,
            location=normalized.location,
            consent_status=normalized.contact_consent,
            raw_first_message=normalized.message,
            is_synthetic_demo=is_synthetic_demo,
            status="NEW",
        )
        db.add(new_lead)
        db.flush()
        return IdentityResolution(
            lead=new_lead,
            action="conflict_review",
            matched_lead_ids=conflict_ids,
            conflict_details=conflict_desc,
        )

    # Case 2: Single existing lead matched -> safe cross-channel merge!
    if len(matched_leads) == 1:
        existing = next(iter(matched_leads.values()))
        # Also detect conflicting email/phone within single record (e.g. same phone, different non-null email)
        soft_conflict = None
        if normalized.email and existing.email and normalized.email != existing.email:
            soft_conflict = (
                f"Matched existing lead {existing.id[:8]} by {matched_by[existing.id]}, "
                "but incoming email differs from stored email."
            )
        elif normalized.phone and existing.phone and normalized.phone != existing.phone:
            soft_conflict = (
                f"Matched existing lead {existing.id[:8]} by {matched_by[existing.id]}, "
                "but incoming phone differs from stored phone."
            )

        _merge_non_null(existing, normalized)
        existing.last_interaction_at = normalized.event_timestamp
        _attach_identities_safely(db, existing, id_pairs, normalized.source)
        db.flush()

        if soft_conflict:
            return IdentityResolution(
                lead=existing,
                action="conflict_review",
                matched_lead_ids=[existing.id],
                conflict_details=soft_conflict,
            )
        return IdentityResolution(
            lead=existing,
            action="merged",
            matched_lead_ids=[existing.id],
        )

    # Case 3: Brand new lead — use savepoint to handle concurrent duplicate inserts cleanly
    new_lead = Lead(
        name=normalized.sender_name,
        primary_source=normalized.source,
        sources=[normalized.source],
        email=normalized.email,
        phone=normalized.phone,
        instagram_id=normalized.instagram_id,
        instagram_username=normalized.instagram_username,
        company=normalized.company,
        location=normalized.location,
        consent_status=normalized.contact_consent,
        raw_first_message=normalized.message,
        is_synthetic_demo=is_synthetic_demo,
        status="NEW",
    )
    db.add(new_lead)
    db.flush()

    for id_type, id_value in id_pairs:
        nested = db.begin_nested()
        try:
            db.add(
                LeadIdentity(
                    lead_id=new_lead.id,
                    identity_type=id_type,
                    identity_value=id_value,
                    source=normalized.source,
                    verified=True,
                )
            )
            db.flush()
            nested.commit()
        except IntegrityError:
            nested.rollback()
            # Concurrent request won the race to register this identity -> merge into winner!
            winner_identity = db.scalar(
                select(LeadIdentity).where(
                    LeadIdentity.identity_type == id_type,
                    LeadIdentity.identity_value == id_value,
                )
            )
            if winner_identity and winner_identity.lead_id != new_lead.id:
                winner = db.get(Lead, winner_identity.lead_id)
                if winner is not None:
                    db.delete(new_lead)
                    db.flush()
                    _merge_non_null(winner, normalized)
                    _attach_identities_safely(db, winner, id_pairs, normalized.source)
                    return IdentityResolution(
                        lead=winner,
                        action="merged",
                        matched_lead_ids=[winner.id],
                    )

    return IdentityResolution(lead=new_lead, action="new_lead", matched_lead_ids=[new_lead.id])
