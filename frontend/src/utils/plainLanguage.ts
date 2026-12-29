/** Shared plain-language labels and formatting helpers for non-technical users. */

export function formatSourceLabel(source: string | null | undefined): string {
  if (!source) return 'Unknown source';
  const s = source.toLowerCase();
  if (s === 'instagram') return 'Instagram (simulated)';
  if (s === 'website') return 'Website';
  if (s === 'email') return 'Email';
  if (s === 'whatsapp_sim') return 'WhatsApp (simulated)';
  return source.charAt(0).toUpperCase() + source.slice(1).replace(/_/g, ' ');
}

export function formatLeadStatus(status: string | null | undefined): string {
  const map: Record<string, string> = {
    NEW: 'New',
    QUALIFYING: 'Checking details',
    AWAITING_REPLY: 'Waiting for reply',
    SCORED: 'Scored',
    FOLLOWUP_SCHEDULED: 'Follow-up scheduled',
    FOLLOWUP_SENT: 'Follow-up sent',
    BOOKING_IN_PROGRESS: 'Offering call slots',
    MEETING_BOOKED: 'Meeting booked',
    HUMAN_REVIEW: 'Needs review',
    HANDED_OVER: 'Assigned to team',
    NURTURE: 'Low-touch follow-up',
    PARKED: 'Parked',
    CLOSED: 'Closed',
    OPTED_OUT: 'Opted out',
    FAILED: 'Needs retry',
  };
  const key = (status || 'NEW').toUpperCase();
  return map[key] || key.charAt(0) + key.slice(1).toLowerCase().replace(/_/g, ' ');
}

export function formatPriorityLabel(classification: string | null | undefined): string {
  if (!classification) return 'Unscored';
  const key = classification.toUpperCase();
  if (key === 'HOT') return 'Hot';
  if (key === 'WARM') return 'Warm';
  if (key === 'COLD') return 'Cold';
  return key.charAt(0) + key.slice(1).toLowerCase();
}

export function formatUrgencyLabel(priority: string | null | undefined): string {
  const key = (priority || 'MEDIUM').toUpperCase();
  if (key === 'HIGH') return 'High urgency';
  if (key === 'MEDIUM') return 'Medium urgency';
  if (key === 'LOW') return 'Low urgency';
  return key.charAt(0) + key.slice(1).toLowerCase();
}

export function formatReviewCategory(category: string | null | undefined): string {
  const map: Record<string, string> = {
    sensitive: 'Sensitive message',
    low_confidence: 'Low confidence',
    identity_conflict: 'Possible duplicate conflict',
    human_request: 'Asked for a person',
    model_failure: 'Processing failure',
    contradiction: 'Conflicting details',
  };
  const key = (category || '').toLowerCase();
  return map[key] || (category ? category.charAt(0).toUpperCase() + category.slice(1).replace(/_/g, ' ') : 'Review');
}

export function formatRouteLabel(route: string | null | undefined): string {
  const map: Record<string, string> = {
    BOOKING: 'Offer consultation slots',
    MEETING_BOOKED: 'Consultation booked',
    FOLLOWUP: 'Send warm follow-up',
    CLARIFY: 'Ask 1–2 clarifying questions',
    NURTURE: 'Low-touch follow-up',
    PARK: 'Park (no outreach)',
    HUMAN_REVIEW: 'Send to human review',
    OPT_OUT: 'Stop outreach (opted out)',
    DUPLICATE_EVENT: 'Ignored duplicate event',
    MERGED: 'Merged with existing lead',
    BOOKING_SLOT_UNAVAILABLE: 'Slot unavailable — re-sent options',
    BOOKING_SLOT_CLARIFY: 'Asked lead to clarify slot',
    FAILED: 'Failed — sent to error queue',
  };
  const key = (route || '').toUpperCase();
  return map[key] || (route ? route.charAt(0) + route.slice(1).toLowerCase().replace(/_/g, ' ') : 'Unknown');
}

export function formatDeliveryStatus(status: string | null | undefined): string {
  const map: Record<string, string> = {
    SIMULATED: 'Simulated',
    SENT: 'Sent',
    PENDING: 'Pending',
    SCHEDULED: 'Scheduled',
    FAILED: 'Failed',
    CANCELLED: 'Cancelled',
    SUPPRESSED: 'Suppressed',
    SKIPPED: 'Not sent',
  };
  const key = (status || '').toUpperCase();
  return map[key] || (status ? status.charAt(0) + status.slice(1).toLowerCase() : '—');
}

export function formatWorkflowStepLabel(node: string, isLiveLlm: boolean): string {
  const map: Record<string, string> = {
    ReceiveLead: 'Received enquiry',
    ValidatePayload: 'Checked form details',
    NormalizeLead: 'Formatted contact fields',
    ResolveIdentity: 'Checked for duplicates',
    CheckConsent: 'Checked consent & opt-out',
    DetectSensitiveContent: 'Checked safety & complaints',
    ExtractQualification: isLiveLlm
      ? 'Read details with AI'
      : 'Read details (offline simulation)',
    ValidateExtraction: 'Verified extracted fields',
    DetectMissingInformation: 'Checked missing details',
    GenerateClarification: 'Prepared clarifying questions',
    PersistQualification: 'Saved details to CRM',
    CalculateScore: 'Calculated lead score',
    AssessConfidence: 'Checked reliability score',
    DecideRoute: 'Chose next step',
    StartBookingConversation: 'Prepared call slots (simulated)',
    ScheduleFollowup: 'Scheduled follow-up or action',
    CreateHumanHandover: 'Sent to Human Review',
    HandleFailure: 'Recorded failure for retry',
    RecordAuditEvent: 'Saved activity record',
    IdempotencyCheck: 'Blocked duplicate replay',
    MatchSlotAndReserve: 'Reserved consultation slot',
  };
  return map[node] || node.replace(/([a-z])([A-Z])/g, '$1 $2');
}

export function formatActivityNodeLabel(node: string | null | undefined): string {
  if (!node) return 'System event';
  return formatWorkflowStepLabel(node, true);
}

export function formatErrorExplanation(category: string | null | undefined): {
  title: string;
  whatHappened: string;
  whatToDo: string;
} {
  const map: Record<string, { title: string; whatHappened: string; whatToDo: string }> = {
    llm_timeout: {
      title: 'Provider timed out',
      whatHappened: 'The language model did not respond within the timeout window.',
      whatToDo: 'Wait a moment and click Retry. If it repeats, check provider status in Settings.',
    },
    rate_limit: {
      title: 'Rate limit reached',
      whatHappened: 'Too many requests were sent to the AI provider in a short time.',
      whatToDo: 'Wait a minute for quota to reset, then click Retry.',
    },
    invalid_json: {
      title: 'Unreadable model response',
      whatHappened: 'The extracted response was not valid structured JSON.',
      whatToDo: 'Review the lead manually in Human Review or retry once.',
    },
    schema_validation: {
      title: 'Details did not pass validation',
      whatHappened: 'After repair attempts, extracted fields still failed required checks.',
      whatToDo: 'Qualify the lead in Human Review, or retry if using a live provider.',
    },
    db_write: {
      title: 'Could not save to database',
      whatHappened: 'A database error stopped this record from saving. No message was sent.',
      whatToDo: 'Verify database connection in Settings, then click Retry.',
    },
    delivery_failure: {
      title: 'Message delivery failed',
      whatHappened: 'The outbound message adapter failed to record or send the message.',
      whatToDo: 'Click Retry to flush due messages safely.',
    },
    calendar_failure: {
      title: 'Calendar slot lookup failed',
      whatHappened: 'Available consultation slots could not be loaded or reserved.',
      whatToDo: 'Check calendar configuration in Settings and follow up with the lead manually.',
    },
    invalid_transition: {
      title: 'Blocked status change',
      whatHappened: 'A workflow tried to move a lead into a status that is not allowed.',
      whatToDo: 'Inspect the lead timeline to confirm its current status before retrying.',
    },
  };
  const key = (category || '').toLowerCase();
  return (
    map[key] || {
      title: 'Workflow error',
      whatHappened: 'An unexpected step error stopped automatic processing.',
      whatToDo: 'Review the technical details below and retry if safe.',
    }
  );
}

export type PresetGroup = 'Sales' | 'Languages' | 'Duplicates' | 'Safety' | 'Other';

const PRESET_GROUP_MAP: Record<string, PresetGroup> = {
  ig_hot_ecommerce: 'Sales',
  web_warm_redesign: 'Sales',
  web_cold_student: 'Sales',
  web_missing_budget: 'Sales',
  ig_telugu_enquiry: 'Languages',
  ig_hinglish_enquiry: 'Languages',
  ig_duplicate_cross_channel: 'Duplicates',
  ig_replayed_webhook: 'Duplicates',
  web_prompt_injection: 'Safety',
  web_complaint: 'Safety',
  ig_opt_out: 'Safety',
  web_human_request: 'Safety',
};

/** Unknown preset IDs are grouped under "Other", never silently under "Sales". */
export function getPresetGroup(presetId: string): PresetGroup {
  return PRESET_GROUP_MAP[presetId] ?? 'Other';
}

/** Matches backend `overview.metrics.pending_reviews` query (`OPEN` or `ACCEPTED`). */
export function isPendingHandoverStatus(status: string | null | undefined): boolean {
  const s = (status || '').toUpperCase();
  return s === 'OPEN' || s === 'ACCEPTED';
}
