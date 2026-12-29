import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ChevronDown, ChevronUp, ShieldAlert } from 'lucide-react';
import { api } from '../services/api';
import { Card, ClassBadge, SourcePill, StatusBadge } from '../components/Badges';
import { ErrorState, LoadingState, ScoreBar } from '../components/States';
import { formatBudget, formatDateTime, formatService } from '../utils/format';

const MAX_POINTS: Record<string, number> = {
  service_fit: 25,
  budget: 20,
  timeline: 20,
  authority: 15,
  intent: 15,
  contactability: 5,
};

export function LeadDetailPage() {
  const { leadId = '' } = useParams();
  const qc = useQueryClient();
  const [whyOpen, setWhyOpen] = useState(true);
  const [owner, setOwner] = useState('');
  const [overrideClass, setOverrideClass] = useState('');
  const [overrideReason, setOverrideReason] = useState('');
  const [msgNotice, setMsgNotice] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ['lead', leadId],
    queryFn: () => api.getLead(leadId),
    enabled: Boolean(leadId),
  });

  const updateMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.updateLead(leadId, body),
    onSuccess: () => {
      setMsgNotice('Saved reviewer update and recorded audit entry.');
      setOverrideReason('');
      void qc.invalidateQueries({ queryKey: ['lead', leadId] });
      void qc.invalidateQueries({ queryKey: ['leads'] });
      void qc.invalidateQueries({ queryKey: ['overview'] });
    },
    onError: (err: Error) => setMsgNotice(`Error: ${err.message}`),
  });

  if (query.isLoading) return <LoadingState label="Loading lead details..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const lead = query.data!;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/leads" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold text-slate-900">
              {lead.name || lead.instagram_username || 'Unnamed Lead'}
            </h1>
            <ClassBadge value={lead.classification} />
            <StatusBadge value={lead.status} />
            {lead.opted_out && <StatusBadge value="OPTED_OUT" />}
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            ID: <span className="font-mono">{lead.id}</span> &bull; {lead.company || 'No company'} &bull; Language: {lead.language || 'en'}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {lead.sources.map((s) => (
            <SourcePill key={s} source={s} />
          ))}
        </div>
      </div>

      {lead.safety_flags.length > 0 && (
        <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div>
            <span className="font-semibold">Safety Flags Detected:</span>{' '}
            {lead.safety_flags.join(', ')}
          </div>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Left 2 columns */}
        <div className="space-y-5 lg:col-span-2">
          {/* Why this score? */}
          <Card className="overflow-hidden">
            <button
              type="button"
              onClick={() => setWhyOpen((o) => !o)}
              className="flex w-full items-center justify-between px-5 py-4 text-left hover:bg-slate-50"
            >
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Why this score?</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Deterministic rubric score: <strong className="tabular-nums text-slate-900">{lead.score}/100</strong>{' '}
                  &bull; Heuristic confidence: <strong className="tabular-nums text-slate-900">{lead.confidence.toFixed(2)}</strong>
                </p>
              </div>
              {whyOpen ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
            </button>
            {whyOpen && (
              <div className="space-y-4 border-t border-slate-100 px-5 py-4">
                <p className="text-sm text-slate-700">{lead.score_reason || 'No scoring explanation recorded.'}</p>
                <div className="grid gap-3 sm:grid-cols-2">
                  {Object.entries(MAX_POINTS).map(([key, max]) => (
                    <ScoreBar
                      key={key}
                      label={key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                      value={lead.scoring_signals[key] ?? 0}
                      max={max}
                    />
                  ))}
                </div>
                {lead.evidence.length > 0 && (
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="text-xs font-semibold text-slate-700">Supporting Verbatim Evidence</div>
                    <ul className="mt-2 space-y-1.5 text-xs text-slate-600">
                      {lead.evidence.map((ev, i) => (
                        <li key={i}>
                          <span className="font-mono font-medium text-indigo-700">{ev.field}</span>: &ldquo;{ev.quote}&rdquo;
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="rounded-lg border border-slate-100 bg-slate-50/70 p-3 text-xs text-slate-600">
                  <div className="font-semibold text-slate-700">Confidence Breakdown (Heuristic, NOT probability)</div>
                  <div className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
                    {Object.entries(lead.confidence_breakdown)
                      .filter(([k]) => k !== 'notes')
                      .map(([k, v]) => (
                        <div key={k}>
                          {k.replace(/_/g, ' ')}: <strong className="tabular-nums text-slate-900">{String(v)}</strong>
                        </div>
                      ))}
                  </div>
                </div>
              </div>
            )}
          </Card>

          {/* Original Enquiry + Extracted Data */}
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Original Enquiry</h2>
            <p className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
              {lead.raw_first_message || '—'}
            </p>
            <h3 className="mt-4 text-xs font-semibold tracking-wide text-slate-500 uppercase">Extracted Information</h3>
            <dl className="mt-2 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-slate-500">Service Category</dt>
                <dd className="font-medium text-slate-900">{formatService(lead.service_category)}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Budget</dt>
                <dd className="font-medium tabular-nums text-slate-900">
                  {formatBudget(lead.budget_min, lead.budget_max, lead.currency)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Timeline</dt>
                <dd className="font-medium text-slate-900">
                  {lead.timeline_days != null ? `${lead.timeline_days} days` : 'Not stated'}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Decision-Maker</dt>
                <dd className="font-medium text-slate-900">
                  {lead.decision_maker === true ? 'Confirmed Yes' : lead.decision_maker === false ? 'No' : 'Unknown'}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Purchase Intent / Urgency</dt>
                <dd className="font-medium capitalize text-slate-900">
                  {lead.purchase_intent || '—'} / {lead.urgency || '—'}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Missing Fields</dt>
                <dd className="text-xs text-amber-700">
                  {lead.missing_fields.length > 0 ? lead.missing_fields.join(', ') : 'None'}
                </dd>
              </div>
            </dl>
          </Card>

          {/* Conversation History */}
          <Card className="p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Conversation History</h2>
              <Link to={`/conversations?lead=${lead.id}`} className="text-xs font-medium text-indigo-600 hover:underline">
                Reply in Conversations
              </Link>
            </div>
            <div className="mt-3 space-y-2.5">
              {lead.messages.length === 0 ? (
                <p className="text-xs text-slate-500">No messages recorded.</p>
              ) : (
                lead.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-lg border p-3 text-xs ${
                      m.direction === 'inbound'
                        ? 'border-slate-200 bg-slate-50'
                        : 'border-indigo-100 bg-indigo-50/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold capitalize text-slate-700">
                        {m.sender_type} ({m.channel})
                      </span>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={m.delivery_status} />
                        <span className="text-[11px] text-slate-400">{formatDateTime(m.created_at)}</span>
                      </div>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-slate-800">{m.body}</p>
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* Audit Timeline */}
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Activity &amp; Status Timeline</h2>
            <div className="mt-3 space-y-2.5">
              {lead.activities.map((a) => (
                <div key={a.id} className="border-l-2 border-indigo-200 pl-3 text-xs">
                  <div className="font-medium text-slate-800">{a.summary}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {formatDateTime(a.created_at)} &bull; Actor: {a.actor}
                    {a.trace_id && ` • Trace: ${a.trace_id.slice(0, 8)}`}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Right Column */}
        <div className="space-y-5">
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Contact Details</h2>
            <dl className="mt-3 space-y-2 text-xs">
              <div><dt className="text-slate-500">Email</dt><dd className="font-medium text-slate-900">{lead.email || '—'}</dd></div>
              <div><dt className="text-slate-500">Phone</dt><dd className="font-medium text-slate-900">{lead.phone || '—'}</dd></div>
              <div><dt className="text-slate-500">Instagram</dt><dd className="font-medium text-slate-900">{lead.instagram_username ? `@${lead.instagram_username}` : '—'}</dd></div>
              <div><dt className="text-slate-500">Location</dt><dd className="font-medium text-slate-900">{lead.location || '—'}</dd></div>
              <div><dt className="text-slate-500">Consent</dt><dd><StatusBadge value={lead.consent_status} /></dd></div>
              <div><dt className="text-slate-500">Next Follow-up</dt><dd className="font-medium text-slate-900">{formatDateTime(lead.next_followup_at)}</dd></div>
            </dl>
          </Card>

          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Meetings &amp; Follow-ups</h2>
            <div className="mt-3 space-y-2 text-xs">
              {lead.bookings.length === 0 ? (
                <p className="text-slate-500">No consultations booked yet.</p>
              ) : (
                lead.bookings.map((b) => (
                  <div key={b.id} className="rounded-lg border border-emerald-100 bg-emerald-50/50 p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-emerald-800">{b.booking_reference}</span>
                      <StatusBadge value={b.status} />
                    </div>
                    <div className="mt-1 text-slate-700">{formatDateTime(b.slot_start_utc)} ({b.timezone})</div>
                    <div className="text-[11px] text-slate-500">{b.platform} &bull; {b.calendar_mode}</div>
                  </div>
                ))
              )}
              {lead.followups.length > 0 && (
                <div className="mt-3 border-t border-slate-100 pt-2">
                  <div className="mb-1 font-semibold text-slate-700">Follow-up Jobs</div>
                  {lead.followups.map((f) => (
                    <div key={f.id} className="flex items-center justify-between py-1">
                      <span className="text-slate-600">{f.job_type.replace(/_/g, ' ')}</span>
                      <StatusBadge value={f.status} />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </Card>

          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Human Review Controls</h2>
            <div className="mt-3 space-y-3">
              <div>
                <label className="text-xs font-medium text-slate-600">Assign Owner</label>
                <input
                  type="text"
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  placeholder={lead.assigned_owner || 'e.g. Sales Lead'}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600">Override Classification</label>
                <select
                  value={overrideClass}
                  onChange={(e) => setOverrideClass(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                >
                  <option value="">Keep current ({lead.classification || 'Unscored'})</option>
                  <option value="HOT">HOT</option>
                  <option value="WARM">WARM</option>
                  <option value="COLD">COLD</option>
                </select>
              </div>
              {overrideClass && (
                <div>
                  <label className="text-xs font-medium text-slate-600">Override Reason (required)</label>
                  <textarea
                    rows={2}
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="Explain why the classification is being changed..."
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                  />
                </div>
              )}
              <button
                type="button"
                disabled={updateMut.isPending || (Boolean(overrideClass) && !overrideReason.trim())}
                onClick={() =>
                  updateMut.mutate({
                    assigned_owner: owner || undefined,
                    override_classification: overrideClass || undefined,
                    override_reason: overrideReason || undefined,
                  })
                }
                className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {updateMut.isPending ? 'Saving...' : 'Save Reviewer Update'}
              </button>
              {msgNotice && <p className="text-xs text-slate-600">{msgNotice}</p>}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
