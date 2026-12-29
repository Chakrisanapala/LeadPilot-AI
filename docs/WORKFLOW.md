# LeadPilot AI — Workflow & Database Diagrams

## 1. End-to-End Agentic Workflow Diagram (LangGraph)

```mermaid
flowchart TD
    IG["Instagram Simulator\n(DM / Comment / Lead Form)"] --> ING["POST /api/v1/webhooks/instagram"]
    WEB["Website Enquiry Form"] --> W_ING["POST /api/v1/leads/website"]
    REP["Customer Reply"] --> R_ING["POST /api/v1/leads/{id}/reply"]

    ING --> IDEM{"Event Idempotency\nUNIQUE(source, external_event_id)"}
    W_ING --> IDEM
    R_ING --> SLOT{"Awaiting\nBooking Slot?"}
    SLOT -- Yes & Valid Slot --> RES["Atomic Reserve Slot\n(Calendar Adapter)"] --> CONF["Booking Confirmation\n(MEETING_BOOKED)"]
    SLOT -- No / Clarifying --> IDEM
    IDEM -- Replay --> RET_DUP["Return Idempotent Response\n(No Duplicate Lead / Action)"]
    IDEM -- New Event --> N1["ReceiveLead -> ValidatePayload\n-> NormalizeLead"]

    N1 --> N2["ResolveIdentity\n(Email / Phone / IG ID)"]
    N2 -- Conflict --> HAND["CreateHumanHandover\n(HIGH Priority)"]
    N2 -- New / Merged --> N3["CheckConsent\n(Preserve Opt-Out & Consent)"]
    N3 --> N4{"DetectSensitiveContent\n(Deterministic Regex + Policy)"}

    N4 -- Opt-Out --> OPT["Cancel Follow-ups\nStatus: OPTED_OUT"]
    N4 -- Legal / Complaint / Abuse / Human Req --> HAND
    N4 -- Safe --> LLM["ExtractQualification\n(Gemini SDK or Offline Mock\n+ Cache & Pacing)"]

    LLM --> VAL{"ValidateExtraction\n(Pydantic v2 Schema)"}
    VAL -- Invalid JSON / Schema --> FIX["Bounded Repair Prompt\n(Max 2 Attempts)"]
    FIX --> VAL
    FIX -- Exhausted / Timeout --> FAIL["FailedJob Error Queue\n+ Safe Fallback"] --> HAND

    VAL -- Valid / Repaired --> MISS["DetectMissingInformation\n-> GenerateClarification"]
    MISS --> PERS["PersistQualification\n(CRM DB)"]
    PERS --> SCORE["CalculateScore (0-100)\nDeterministic Python Rubric"]
    SCORE --> CONF_N["AssessConfidence\n(Heuristic Reliability)"]
    CONF_N --> ROUTE{"DecideRoute\n(Strict Priority Order)"}

    ROUTE -- "P1: Opt-Out" --> OPT
    ROUTE -- "P2-P4: Sensitive / Low Conf / Contradiction" --> HAND
    ROUTE -- "P5: High-Potential Missing Budget/Time" --> CLAR["Ask 1-2 Questions\nSchedule 24h Timeout\n(AWAITING_REPLY)"]
    ROUTE -- "P6: HOT (75-100)" --> BOOK["StartBookingConversation\nOffer Open Slots\n(BOOKING_IN_PROGRESS)"]
    ROUTE -- "P7: WARM (45-74)" --> WARM["Warm Personalized Follow-up\nSchedule Reminder\n(FOLLOWUP_SENT)"]
    ROUTE -- "P8: COLD (0-44)" --> COLD["Spam/Student: PARKED\nExploratory: NURTURE"]

    CLAR --> AUD["RecordAuditEvent\n(Masked PII, Model, Prompt Hash)"]
    BOOK --> AUD
    WARM --> AUD
    COLD --> AUD
    OPT --> AUD
    HAND --> AUD
    CONF --> AUD
    AUD --> END_NODE(["Complete"])
```

## 2. Database Entity-Relationship Diagram (16 Tables)

```mermaid
erDiagram
    LEADS ||--o{ LEAD_IDENTITIES : "resolved via"
    LEADS ||--o{ INBOUND_EVENTS : "triggered by"
    LEADS ||--o{ QUALIFICATION_RESULTS : "extracted into"
    LEADS ||--o{ LEAD_SCORES : "scored in"
    LEADS ||--o{ CONVERSATIONS : "owns"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    LEADS ||--o{ ACTIVITIES : "tracks"
    LEADS ||--o{ HUMAN_HANDOVERS : "escalated to"
    LEADS ||--o{ FOLLOWUP_JOBS : "schedules"
    LEADS ||--o{ MEETING_BOOKINGS : "books"
    LEADS ||--o{ AUDIT_LOGS : "audited in"
    LEADS ||--o{ FAILED_JOBS : "recovers via"
    LEADS ||--o{ HUMAN_FEEDBACK : "reviewed in"
    HUMAN_HANDOVERS ||--o{ HUMAN_FEEDBACK : "captures"

    LEADS {
        string id PK
        string primary_source
        json sources
        string email
        string phone
        string instagram_id
        string service_category
        float budget_min
        float budget_max
        int timeline_days
        bool decision_maker
        int score
        string classification
        float confidence
        string status
        bool opted_out
    }

    INBOUND_EVENTS {
        string id PK
        string lead_id FK
        string source "UNIQUE with external_event_id"
        string external_event_id "UNIQUE with source"
        string dedup_action
        string trace_id
    }

    LEAD_IDENTITIES {
        string id PK
        string lead_id FK
        string identity_type "UNIQUE with identity_value"
        string identity_value "UNIQUE with identity_type"
    }

    MEETING_BOOKINGS {
        string id PK
        string lead_id FK
        string booking_reference UK
        string active_slot_key UK "NULL when cancelled"
        datetime slot_start_utc
        string status
    }

    FOLLOWUP_JOBS {
        string id PK
        string lead_id FK
        string idempotency_key UK
        datetime scheduled_for
        string status
    }
```

## 3. Code-Enforced Lead Status Machine

Key transitions enforced in `backend/app/workflows/state_machine.py` (rejected in Python if illegal):
- `NEW` → `QUALIFYING` | `HUMAN_REVIEW` | `OPTED_OUT` | `FAILED` | `PARKED`
- `QUALIFYING` → `AWAITING_REPLY` | `SCORED` | `HUMAN_REVIEW` | `OPTED_OUT` | `FAILED`
- `AWAITING_REPLY` → `QUALIFYING` | `SCORED` | `HUMAN_REVIEW` | `OPTED_OUT` | `FAILED` | `PARKED`
- `SCORED` → `BOOKING_IN_PROGRESS` | `FOLLOWUP_SCHEDULED` | `FOLLOWUP_SENT` | `NURTURE` | `PARKED` | `HUMAN_REVIEW` | `AWAITING_REPLY` | `OPTED_OUT` | `FAILED` | `CLOSED`
- `BOOKING_IN_PROGRESS` → `MEETING_BOOKED` | `QUALIFYING` | `FOLLOWUP_SCHEDULED` | `HUMAN_REVIEW` | `OPTED_OUT` | `PARKED` | `CLOSED` | `FAILED`
- `HUMAN_REVIEW` → `HANDED_OVER` | `SCORED` | `QUALIFYING` | `BOOKING_IN_PROGRESS` | `FOLLOWUP_SCHEDULED` | `NURTURE` | `PARKED` | `OPTED_OUT` | `CLOSED`
- **`OPTED_OUT`** → `HUMAN_REVIEW` | `CLOSED` *(cannot re-enter automated sales/marketing states!)*
