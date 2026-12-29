import type {
  EvaluationPayload,
  HandoverItem,
  HealthResponse,
  IngestResponse,
  LeadDetail,
  LeadMessage,
  LeadSummary,
  OverviewResponse,
  SamplePreset,
} from '../types/api';

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = (await res.json()) as { detail?: string };
      if (err.detail) msg = err.detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  overview: () => request<OverviewResponse>('/overview'),
  listLeads: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    return request<{ total: number; page: number; page_size: number; items: LeadSummary[] }>(
      `/leads?${qs.toString()}`
    );
  },
  getLead: (id: string) => request<LeadDetail>(`/leads/${encodeURIComponent(id)}`),
  updateLead: (id: string, body: Record<string, unknown>) =>
    request<LeadSummary>(`/leads/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  exportLeadsUrl: (params: Record<string, string | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    return `${BASE_URL}/leads/export.csv?${qs.toString()}`;
  },
  samples: () => request<{ samples: SamplePreset[] }>('/demo/samples'),
  loadDemo: () => request<{ loaded: number; skipped_idempotent: number }>('/demo/load', { method: 'POST' }),
  ingestInstagram: (payload: Record<string, unknown>) =>
    request<IngestResponse>('/webhooks/instagram', { method: 'POST', body: JSON.stringify(payload) }),
  ingestWebsite: (payload: Record<string, unknown>) =>
    request<IngestResponse>('/leads/website', { method: 'POST', body: JSON.stringify(payload) }),
  replyLead: (leadId: string, message: string, channel?: string) =>
    request<IngestResponse>(`/leads/${encodeURIComponent(leadId)}/reply`, {
      method: 'POST',
      body: JSON.stringify({ message, channel }),
    }),
  listConversations: () =>
    request<{
      items: Array<{
        id: string;
        lead_id: string;
        lead_name: string;
        company: string | null;
        channel: string;
        classification: string | null;
        score: number;
        status: string;
        opted_out: boolean;
        awaiting_type: string | null;
        offered_slots: Array<{ index: number; label: string }>;
        message_count: number;
        last_message: string;
        last_message_at: string;
      }>;
    }>('/conversations'),
  getConversation: (leadId: string) =>
    request<{
      lead: LeadSummary;
      conversation: {
        id: string | null;
        awaiting_type: string | null;
        offered_slots: Array<{ index: number; label: string }>;
        pending_questions: string[];
      };
      messages: LeadMessage[];
    }>(`/conversations/${encodeURIComponent(leadId)}`),
  listReviews: (status?: string) =>
    request<{ items: HandoverItem[] }>(`/reviews${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  actOnReview: (id: string, body: Record<string, unknown>) =>
    request<{ id: string; status: string; lead_status: string; classification: string }>(
      `/reviews/${encodeURIComponent(id)}/action`,
      { method: 'POST', body: JSON.stringify(body) }
    ),
  feedbackReport: () =>
    request<{
      total_feedback_entries: number;
      disagreement_count: number;
      agreement_rate: number | null;
      accepted_handovers: number;
      note: string;
      disagreements: Array<Record<string, unknown>>;
    }>('/reviews/feedback-report'),
  listMeetings: () =>
    request<{
      calendar_adapter: string;
      items: Array<{
        id: string;
        lead_id: string;
        lead_name: string;
        company: string | null;
        primary_source: string | null;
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
    }>('/meetings'),
  openSlots: () =>
    request<{
      calendar_mode: string;
      timezone: string;
      slots: Array<{ index: number; label: string; start_utc: string; end_utc: string; slot_key: string }>;
    }>('/meetings/slots'),
  cancelMeeting: (id: string, reason?: string) =>
    request<{ id: string; status: string }>(`/meetings/${encodeURIComponent(id)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ action: 'cancel', reason }),
    }),
  listLogs: (params: Record<string, string | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    return request<{
      items: Array<{
        id: string;
        trace_id: string;
        lead_id: string | null;
        workflow_node: string;
        action: string;
        sanitized_input: Record<string, unknown>;
        validated_output: Record<string, unknown>;
        model_identifier: string | null;
        prompt_version: string | null;
        decision: string | null;
        scoring_signals: Record<string, number>;
        outcome: string;
        duration_ms: number;
        created_at: string;
      }>;
    }>(`/logs?${qs.toString()}`);
  },
  listErrors: (status?: string) =>
    request<{
      counts: { unresolved: number; recovered: number; ignored: number };
      items: Array<{
        id: string;
        trace_id: string;
        lead_id: string | null;
        error_category: string;
        failed_step: string;
        sanitized_error: string;
        retry_count: number;
        max_retries: number;
        resolution_status: string;
        last_attempt_at: string;
        created_at: string;
      }>;
    }>(`/errors${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  retryError: (id: string) =>
    request<Record<string, unknown>>(`/errors/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  ignoreError: (id: string) =>
    request<Record<string, unknown>>(`/errors/${encodeURIComponent(id)}/ignore`, { method: 'POST' }),
  getSettings: () =>
    request<{
      provider: Record<string, unknown>;
      infrastructure: Record<string, unknown>;
      policy: Record<string, unknown>;
    }>('/settings'),
  updateSettings: (body: Record<string, unknown>) =>
    request<{ policy: Record<string, unknown>; updated_keys: string[] }>('/settings', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  advanceClock: (hours = 25) =>
    request<{ as_of: string; processed_count: number; remaining_future: number; results: Array<Record<string, unknown>> }>(
      '/scheduler/advance',
      { method: 'POST', body: JSON.stringify({ hours }) }
    ),
  datasetSummary: () =>
    request<{
      exists: boolean;
      dataset_version: string;
      total_scenarios: number;
      categories: Record<string, number>;
      splits: Record<string, number>;
    }>('/evaluation/dataset'),
  latestEval: () => request<EvaluationPayload>('/evaluation/latest'),
  evalDownloadUrl: (filename: string) => `${BASE_URL}/evaluation/download/${encodeURIComponent(filename)}`,
};
