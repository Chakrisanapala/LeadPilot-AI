"""Integration tests covering ingestion, idempotency, dedup, booking, errors, reviews, and API."""

from __future__ import annotations

import json
import threading

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents.base import BaseLLMProvider, LLMTimeoutError, RawLLMResponse
from app.database.models import FailedJob, FollowupJob, HumanHandover, Lead, MeetingBooking, Message
from app.database.session import get_session_factory
from app.guardrails.rate_limits import check_dispatch_allowed
from app.integrations.delivery import SimulatedDeliveryAdapter
from app.schemas.lead import CustomerReplyPayload, InstagramWebhookPayload, WebsiteLeadPayload
from app.services.lead_pipeline import handle_customer_reply, ingest_instagram_lead, ingest_website_lead
from app.workers.scheduler import advance_clock_and_process


class RepairOnceProvider(BaseLLMProvider):
    provider_name = "stub-repair"
    model_name = "stub-repair-v1"
    is_live_llm = False

    def __init__(self) -> None:
        self.calls = 0

    def generate_json(self, **kwargs) -> RawLLMResponse:
        self.calls += 1
        if self.calls == 1:
            return RawLLMResponse(text="{invalid json", provider=self.provider_name, model_name=self.model_name, is_live_llm=False)
        valid = {
            "name": "Ravi",
            "business_need": "Ecommerce website",
            "service_category": "ecommerce",
            "budget_min": 100000,
            "budget_max": 100000,
            "currency": "INR",
            "timeline_days": 21,
            "decision_maker": True,
            "purchase_intent": "high",
            "urgency": "immediate",
            "language": "en",
            "missing_fields": [],
            "evidence": [{"field": "service_category", "quote": "ecommerce"}],
            "safety_flags": [],
            "clarifying_questions": [],
            "contradictions": [],
            "is_spam_or_irrelevant": False,
            "is_student_or_academic": False,
            "extraction_confidence": 0.9,
        }
        return RawLLMResponse(text=json.dumps(valid), provider=self.provider_name, model_name=self.model_name, is_live_llm=False)


class AlwaysMalformedProvider(BaseLLMProvider):
    provider_name = "stub-bad"
    model_name = "stub-bad-v1"
    is_live_llm = False

    def generate_json(self, **kwargs) -> RawLLMResponse:
        return RawLLMResponse(text="not json at all", provider=self.provider_name, model_name=self.model_name, is_live_llm=False)


class TimeoutProvider(BaseLLMProvider):
    provider_name = "stub-timeout"
    model_name = "stub-timeout-v1"
    is_live_llm = False

    def generate_json(self, **kwargs) -> RawLLMResponse:
        raise LLMTimeoutError("Simulated LLM timeout")


def test_event_idempotency_and_cross_channel_dedup(isolated_db: Session) -> None:
    p_ig = InstagramWebhookPayload(
        event_id="ev_idem_001",
        sender_id="ig_owner_1",
        username="kavya_shop",
        name="Kavya Reddy",
        email="kavya.reddy@example.com",
        phone="+91 98480 11223",
        message="I am the owner. Need an ecommerce website in 3 weeks, budget 1.2 lakh INR.",
    )
    r1 = ingest_instagram_lead(isolated_db, p_ig)
    r2 = ingest_instagram_lead(isolated_db, p_ig)
    assert r1.idempotent_replay is False
    assert r1.classification == "HOT"
    assert r1.route == "BOOKING"
    assert r2.idempotent_replay is True
    assert r2.lead_id == r1.lead_id
    assert isolated_db.query(Lead).count() == 1
    assert isolated_db.query(Message).filter(Message.direction == "outbound").count() == 1

    # Same person submits website form with uppercase email & different phone formatting
    p_web = WebsiteLeadPayload(
        event_id="ev_cross_002",
        name="Kavya Reddy",
        email="KAVYA.REDDY@example.com",
        phone="9848011223",
        company="Deccan Handlooms",
        message="Also submitting via website.",
        contact_consent=True,
    )
    r3 = ingest_website_lead(isolated_db, p_web)
    assert r3.dedup_action == "merged"
    assert r3.lead_id == r1.lead_id
    assert isolated_db.query(Lead).count() == 1
    lead = isolated_db.get(Lead, r1.lead_id)
    assert lead is not None
    assert set(lead.sources) == {"instagram", "website"}
    assert lead.company == "Deccan Handlooms"  # Enriched without overwriting existing good fields
    assert lead.budget_min == 120000.0


def test_identity_conflict_routes_to_human_review(isolated_db: Session) -> None:
    ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(event_id="c1", name="A One", email="a1@example.com", phone="+91 98200 10001", message="Need website.", contact_consent=True),
    )
    ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(event_id="c2", name="B Two", email="b2@example.com", phone="+91 98200 20002", message="Need app.", contact_consent=True),
    )
    r_conflict = ingest_instagram_lead(
        isolated_db,
        InstagramWebhookPayload(event_id="c3", sender_id="ig_c3", email="a1@example.com", phone="+91 98200 20002", message="Need chatbot."),
    )
    assert r_conflict.dedup_action == "conflict_review"
    assert r_conflict.route == "HUMAN_REVIEW"
    assert isolated_db.query(HumanHandover).filter(HumanHandover.category == "identity_conflict").count() == 1


def test_concurrent_duplicate_webhooks(isolated_db: Session) -> None:
    results = []
    errors = []

    def _send() -> None:
        s = get_session_factory()()
        try:
            res = ingest_instagram_lead(
                s,
                InstagramWebhookPayload(
                    event_id="concurrent_ev_99",
                    sender_id="ig_conc",
                    email="conc@example.com",
                    message="Owner needing website in 2 weeks, budget 1 lakh.",
                ),
            )
            results.append(res)
        except Exception as exc:
            errors.append(exc)
        finally:
            s.close()

    threads = [threading.Thread(target=_send) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(results) == 4
    assert sum(1 for r in results if not r.idempotent_replay) == 1
    assert sum(1 for r in results if r.idempotent_replay) == 3
    assert isolated_db.query(Lead).count() == 1


def test_clarification_reply_rescore_and_multi_turn_booking_no_double_book(isolated_db: Session) -> None:
    # Missing budget -> CLARIFY
    r1 = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(
            event_id="clarify_001",
            name="Ananya Sharma",
            email="ananya@example.com",
            phone="+91 99000 77889",
            service_required="AI-powered business automation",
            timeline="2 weeks",
            message="I am the founder of a diagnostics chain and urgently need AI automation.",
            contact_consent=True,
        ),
    )
    assert r1.route == "CLARIFY"
    assert r1.status == "AWAITING_REPLY"

    # Lead replies with budget -> rescores HOT -> offers booking slots
    r2 = handle_customer_reply(
        isolated_db,
        r1.lead_id,
        CustomerReplyPayload(event_id="reply_001", message="Our budget is 1.5 lakh INR and ready to start."),
    )
    assert r2.classification == "HOT"
    assert r2.route == "BOOKING"
    assert r2.status == "BOOKING_IN_PROGRESS"

    # Lead picks option 1 -> reserves slot
    r3 = handle_customer_reply(
        isolated_db,
        r1.lead_id,
        CustomerReplyPayload(event_id="reply_002", message="Option 1 works great for me!"),
    )
    assert r3.route == "MEETING_BOOKED"
    assert r3.status == "MEETING_BOOKED"
    assert r3.booking_reference is not None
    assert isolated_db.query(MeetingBooking).count() == 1

    # Second hot lead cannot double-book the exact same slot!
    hot2 = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(
            event_id="hot_second",
            name="Vikram Rao",
            email="vikram.r@example.com",
            phone="+91 98490 88776",
            service_required="E-commerce solutions",
            budget="1.5 lakh",
            timeline="2 weeks",
            message="I am the owner and ready to start immediately.",
            contact_consent=True,
        ),
    )
    assert hot2.route == "BOOKING"
    b1 = isolated_db.query(MeetingBooking).first()
    assert b1 is not None
    # Offered slots for hot2 should skip b1's slot key
    hot2_reply = handle_customer_reply(
        isolated_db,
        hot2.lead_id,
        CustomerReplyPayload(event_id="reply_hot2", message="1"),
    )
    assert hot2_reply.route == "MEETING_BOOKED"
    bookings = isolated_db.query(MeetingBooking).all()
    assert len(bookings) == 2
    assert bookings[0].active_slot_key != bookings[1].active_slot_key


def test_opt_out_cancels_scheduled_followup_and_rate_limits(isolated_db: Session) -> None:
    w = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(
            event_id="warm_opt",
            name="Priya",
            email="priya.opt@example.com",
            service_required="Website development",
            timeline="2 months",
            message="Planning a website redesign in two months, flexible budget.",
            contact_consent=True,
        ),
    )
    assert w.route == "FOLLOWUP"
    assert isolated_db.query(FollowupJob).filter(FollowupJob.status == "SCHEDULED").count() == 1

    # Rate limit blocks second immediate proactive message
    lead = isolated_db.get(Lead, w.lead_id)
    assert lead is not None
    gate = check_dispatch_allowed(isolated_db, lead, is_proactive=True, max_proactive_per_7_days=3, min_interval_hours=24)
    assert gate.allowed is False

    # Opt-out cancels queued follow-up and blocks further outreach
    opt = handle_customer_reply(
        isolated_db,
        w.lead_id,
        CustomerReplyPayload(event_id="opt_reply", message="Stop sending me messages please."),
    )
    assert opt.route == "OPT_OUT"
    assert opt.status == "OPTED_OUT"
    assert isolated_db.query(FollowupJob).filter(FollowupJob.status == "SCHEDULED").count() == 0

    # Advancing clock does NOT message opted-out lead
    sched = advance_clock_and_process(isolated_db, hours=48.0)
    assert sched["processed_count"] == 0


def test_clarification_timeout_via_test_clock(isolated_db: Session) -> None:
    r = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(
            event_id="timeout_001",
            name="Owner T",
            email="ownert@example.com",
            service_required="AI-powered business automation",
            timeline="2 weeks",
            message="I am the owner needing urgent AI automation.",
            contact_consent=True,
        ),
    )
    assert r.status == "AWAITING_REPLY"
    sched = advance_clock_and_process(isolated_db, hours=25.0)
    assert sched["processed_count"] == 1
    lead = isolated_db.get(Lead, r.lead_id)
    assert lead is not None
    assert lead.status == "FOLLOWUP_SENT"


def test_repair_fallback_timeout_and_delivery_failure(isolated_db: Session) -> None:
    # Repair succeeds on attempt 1
    p_fix = RepairOnceProvider()
    r_fix = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(event_id="rep_001", name="Ravi", email="ravi@example.com", message="Need ecommerce."),
        llm_provider=p_fix,
    )
    assert p_fix.calls == 2
    assert r_fix.classification == "HOT"

    # Persistent malformed JSON -> fallback -> HUMAN_REVIEW + FailedJob
    r_bad = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(event_id="bad_001", name="Bad", email="bad@example.com", message="Need software."),
        llm_provider=AlwaysMalformedProvider(),
    )
    assert r_bad.route == "HUMAN_REVIEW"
    assert isolated_db.query(FailedJob).filter(FailedJob.error_category == "schema_validation").count() == 1

    # Timeout -> safe fallback + HUMAN_REVIEW + FailedJob
    r_to = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(event_id="to_001", name="Timeout", email="to@example.com", message="Need website."),
        llm_provider=TimeoutProvider(),
    )
    assert r_to.route == "HUMAN_REVIEW"
    assert isolated_db.query(FailedJob).filter(FailedJob.error_category == "schema_validation").count() == 2

    # Delivery failure recorded safely in FailedJob + message status FAILED
    failing_delivery = SimulatedDeliveryAdapter(fail_next=True)
    r_del = ingest_website_lead(
        isolated_db,
        WebsiteLeadPayload(
            event_id="del_001",
            name="DelFail",
            email="del@example.com",
            service_required="E-commerce solutions",
            budget="1.5 lakh",
            timeline="2 weeks",
            message="I am the owner ready to start.",
            contact_consent=True,
        ),
        delivery_adapter=failing_delivery,
    )
    assert r_del.delivery_status == "FAILED"
    assert isolated_db.query(FailedJob).filter(FailedJob.error_category == "delivery_failure").count() == 1


def test_api_end_to_end_demo_review_csv_and_security(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["llm"]["is_live_llm"] is False

    # Load synthetic demo data twice (idempotent)
    d1 = client.post("/api/v1/demo/load")
    assert d1.status_code == 200
    assert d1.json()["loaded"] >= 8
    d2 = client.post("/api/v1/demo/load")
    assert d2.json()["loaded"] == 0

    overview = client.get("/api/v1/overview").json()
    assert overview["metrics"]["total_leads"] >= 8

    # CSV export neutralizes formula injection
    client.post(
        "/api/v1/leads/website",
        json={"event_id": "csv_inj", "name": "=CMD|' /C calc'!A0", "email": "formula@example.com", "message": "Just browsing."},
    )
    csv_resp = client.get("/api/v1/leads/export.csv")
    assert csv_resp.status_code == 200
    assert "'=CMD" in csv_resp.text

    # Human review workflow + feedback report
    reviews = client.get("/api/v1/reviews").json()["items"]
    assert len(reviews) >= 1
    hid = reviews[0]["id"]
    act = client.post(
        f"/api/v1/reviews/{hid}/action",
        json={"action": "accept", "reviewer": "Sanapala", "override_classification": "COLD", "override_reason": "Verified out of scope"},
    )
    assert act.status_code == 200
    fb = client.get("/api/v1/reviews/feedback-report").json()
    assert fb["total_feedback_entries"] == 1

    # Path traversal rejected on evaluation download
    bad_dl = client.get("/api/v1/evaluation/download/..%2F..%2F.env")
    assert bad_dl.status_code in {400, 404}
