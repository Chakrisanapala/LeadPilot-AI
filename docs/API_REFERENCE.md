# LeadPilot AI — REST API Reference

Base URL (local): `http://127.0.0.1:8000/api/v1`  
Interactive OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

> **Admin auth note:** When `ADMIN_API_KEY` is set in `backend/.env` (or `APP_ENV=production`), admin endpoints require header `X-API-Key: <your-key>`.

## Ingestion & Replies
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/webhooks/instagram` | Ingest simulated Instagram DM, comment, or lead form submission (`InstagramWebhookPayload`). |
| `POST` | `/leads/website` | Ingest website enquiry form (`WebsiteLeadPayload`). |
| `POST` | `/leads/{lead_id}/reply` | Process inbound reply, resume persisted conversation, handle clarification rescoring or booking slot reservation. |

## CRM & Overview
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/overview` | Aggregated DB-derived KPIs, distribution, source counts, 7-day trend, funnel, recent leads & reviews. |
| `GET` | `/leads` | Paginated, searchable, sortable, filterable leads list (`q`, `source`, `classification`, `status`, `min_confidence`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `page`, `page_size`). |
| `GET` | `/leads/export.csv` | Formula-injection-safe CSV export matching current filters. |
| `GET` | `/leads/{lead_id}` | Full lead record, signals, evidence, confidence breakdown, messages, activities, handovers, bookings, follow-ups, audit logs. |
| `PATCH` | `/leads/{lead_id}` | *(Admin)* Assign owner, state-machine-enforced status change, or classification override (requires `override_reason`, logs `human_feedback`). |

## Conversations, Reviews, Meetings
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/conversations` | List conversations with awaiting state and offered booking slots. |
| `GET` | `/conversations/{lead_id}` | Full message thread with delivery statuses. |
| `GET` | `/reviews` | Human review queue (`?status=OPEN|ACCEPTED|RESOLVED|CLOSED`). |
| `POST` | `/reviews/{handover_id}/action` | *(Admin)* `accept`, `resolve`, `close`, `assign`, or `update` a handover (persists `human_feedback`). |
| `GET` | `/reviews/feedback-report` | Disagreement & acceptance summary comparing AI predictions vs reviewer decisions. |
| `GET` | `/meetings` | All consultation bookings with adapter mode (`simulated` / `google_calendar`). |
| `GET` | `/meetings/slots` | Next unbooked available consultation slots. |
| `POST` | `/meetings/{booking_id}/cancel` | *(Admin)* Cancel booking and clear `active_slot_key` so slot becomes bookable again. |

## Observability, Errors, Evaluation & System
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | DB connection, effective LLM provider (`LIVE LLM` vs `OFFLINE SIMULATION`), model, prompt version, adapters. |
| `GET` | `/logs` | Masked audit trace records (`node`, `outcome`, `trace_id`, `lead_id`, `limit`). |
| `GET` | `/errors` | Error queue counts and items (`?status=UNRESOLVED|RECOVERED|IGNORED`). |
| `POST` | `/errors/{job_id}/retry` | *(Admin)* Idempotent retry of a failed job. |
| `POST` | `/errors/{job_id}/ignore` | *(Admin)* Mark failed job ignored. |
| `GET` | `/followups` | Scheduled/executed/cancelled follow-up jobs. |
| `POST` | `/scheduler/advance` | *(Admin)* Deterministic test clock advance (`{"hours": 25}`) executing due jobs. |
| `GET` | `/settings` | Non-secret provider health, infrastructure status, and active policy. |
| `PATCH` | `/settings` | *(Admin)* Persist editable scoring thresholds, rate limits, and active prompt version (`v1` / `v2`). |
| `GET` | `/demo/samples` | Load simulator presets from `sample_payloads/`. |
| `POST` | `/demo/load` | *(Admin)* Idempotently load synthetic demo leads. |
| `GET` | `/evaluation/dataset` | Dataset size, category distribution, and dev/held-out split counts. |
| `GET` | `/evaluation/latest` | Latest measured JSON evaluation results (or empty state if unrun). |
| `GET` | `/evaluation/download/{filename}` | Download allow-listed evaluation JSON files. |
