export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  demo_mode: boolean;
  database: {
    status: string;
    dialect: string;
    error: string | null;
  };
  llm: {
    configured_provider: string;
    effective_provider: string;
    is_live_llm: boolean;
    model: string;
    api_key_configured: boolean;
    fallback_reason: string | null;
    active_prompt_version: string;
  };
  adapters: {
    delivery: string;
    calendar: string;
    timezone: string;
  };
  timestamp: string;
}

export interface LeadSummary {
  id: string;
  name: string | null;
  company: string | null;
  primary_source: string;
  sources: string[];
  email: string | null;
  phone: string | null;
  instagram_username: string | null;
  service_category: string | null;
  business_need: string | null;
  budget_min: number | null;
  budget_max: number | null;
  currency: string | null;
  timeline_days: number | null;
  decision_maker: boolean | null;
  score: number;
  classification: 'HOT' | 'WARM' | 'COLD' | null;
  confidence: number;
  status: string;
  assigned_owner: string | null;
  consent_status: string;
  opted_out: boolean;
  safety_flags: string[];
  is_synthetic_demo: boolean;
  created_at: string;
  updated_at: string;
  last_interaction_at: string;
  next_followup_at: string | null;
}

export interface LeadMessage {
  id: string;
  direction: string;
  sender_type: string;
  channel: string;
  template_name: string | null;
  body: string;
  delivery_status: string;
  is_proactive: boolean;
  meta?: Record<string, unknown>;
  created_at: string;
}

export interface LeadDetail extends LeadSummary {
  location: string | null;
  instagram_id: string | null;
  purchase_intent: string | null;
  urgency: string | null;
  language: string | null;
  raw_first_message: string | null;
  extracted_data: Record<string, unknown>;
  missing_fields: string[];
  evidence: Array<{ field: string; quote: string }>;
  scoring_signals: Record<string, number>;
  score_reason: string | null;
  confidence_breakdown: Record<string, unknown>;
  conversation_state: {
    id: string;
    awaiting_type: string | null;
    pending_questions: string[];
    offered_slots: Array<{ index: number; label: string; slot_key: string; timezone: string }>;
  } | null;
  messages: LeadMessage[];
  activities: Array<{
    id: string;
    activity_type: string;
    summary: string;
    from_status: string | null;
    to_status: string | null;
    actor: string;
    details: Record<string, unknown>;
    trace_id: string | null;
    created_at: string;
  }>;
  handovers: Array<{
    id: string;
    priority: string;
    category: string;
    escalation_reason: string;
    recommended_next_action: string;
    status: string;
    assigned_owner: string | null;
    resolution_notes: string | null;
    created_at: string;
  }>;
  bookings: Array<{
    id: string;
    booking_reference: string;
    slot_start_utc: string;
    slot_end_utc: string;
    timezone: string;
    platform: string;
    calendar_mode: string;
    meeting_link: string | null;
    status: string;
    notes: string | null;
  }>;
  followups: Array<{
    id: string;
    job_type: string;
    status: string;
    scheduled_for: string;
    last_error: string | null;
  }>;
  qualification_history: Array<{
    id: string;
    provider: string;
    model_name: string;
    prompt_version: string;
    validation_status: string;
    repair_attempts: number;
    latency_ms: number;
    cache_hit: boolean;
    created_at: string;
  }>;
  audit_logs: Array<{
    id: string;
    trace_id: string;
    workflow_node: string;
    action: string;
    model_identifier: string | null;
    prompt_version: string | null;
    decision: string | null;
    outcome: string;
    duration_ms: number;
    created_at: string;
  }>;
}

export interface WorkflowStepTrace {
  node: string;
  status: string;
  duration_ms: number;
  summary: string;
  details: Record<string, unknown>;
}

export interface IngestResponse {
  trace_id: string;
  idempotent_replay: boolean;
  dedup_action: string;
  lead_id: string | null;
  inbound_event_id: string;
  status: string;
  score: number | null;
  classification: string | null;
  confidence: number | null;
  route: string;
  provider: string;
  model_name: string;
  prompt_version: string;
  is_live_llm: boolean;
  reason: string;
  signals: Record<string, number>;
  extracted: Record<string, unknown>;
  missing_fields: string[];
  safety_flags: string[];
  generated_message: string | null;
  delivery_status: string | null;
  normalized_record: Record<string, unknown>;
  booking_reference: string | null;
  handover_id: string | null;
  duration_ms: number;
  steps: WorkflowStepTrace[];
}

export interface OverviewResponse {
  metrics: {
    total_leads: number;
    hot_leads: number;
    warm_leads: number;
    cold_leads: number;
    pending_reviews: number;
    meetings_booked: number;
    followups_scheduled: number;
    duplicates_prevented: number;
    avg_qualification_ms: number;
    opted_out_leads: number;
  };
  distribution: Array<{ name: string; value: number }>;
  by_source: Array<{ name: string; value: number }>;
  activity_over_time: Array<{ date: string; leads: number }>;
  funnel: Array<{ stage: string; count: number }>;
  recent_leads: LeadSummary[];
  priority_reviews: Array<{
    id: string;
    lead_id: string;
    priority: string;
    category: string;
    escalation_reason: string;
    status: string;
    created_at: string;
  }>;
  recent_activity: Array<{
    id: string;
    lead_id: string;
    activity_type: string;
    summary: string;
    created_at: string;
  }>;
}

export interface SamplePreset {
  id: string;
  label: string;
  channel: 'instagram' | 'website';
  include_in_demo_seed?: boolean;
  description: string;
  payload: Record<string, unknown>;
}

export interface HandoverItem {
  id: string;
  lead_id: string;
  lead_name: string;
  company: string | null;
  lead_status: string | null;
  score: number;
  classification: string | null;
  confidence: number;
  priority: string;
  category: string;
  escalation_reason: string;
  recommended_next_action: string;
  snapshot: Record<string, unknown>;
  status: string;
  assigned_owner: string | null;
  resolution_notes: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface EvaluationPayload {
  has_results: boolean;
  message?: string;
  comparison?: Record<string, unknown>;
  v1?: EvaluationVariant;
  v2?: EvaluationVariant;
  available_files?: string[];
}

export interface EvaluationVariant {
  metadata: {
    run_timestamp_utc: string;
    provider: string;
    model_name: string;
    is_live_llm: boolean;
    evaluation_mode: string;
    honesty_note: string;
    prompt_version: string;
    prompt_hash: string;
    dataset_version: string;
    total_scenarios: number;
    classification_denominator: number;
    routing_denominator: number;
    duplicate_denominator: number;
    non_null_field_denominator: number;
    null_discipline_denominator: number;
  };
  metrics: Record<string, number | null>;
  confusion_matrix: Record<string, Record<string, number>>;
  per_class: Record<string, { precision: number; recall: number; f1: number; support: number; tp: number; fp: number; fn: number }>;
  per_field_extraction: Record<string, { accuracy: number; correct: number; total: number }>;
  confidence_reliability: Array<{ band: string; count: number; avg_confidence: number | null; observed_accuracy: number | null }>;
  failures: Array<Record<string, unknown>>;
  cases: Array<Record<string, unknown>>;
}
