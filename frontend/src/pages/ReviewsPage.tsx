import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { Card, ClassBadge, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime } from '../utils/format';

export function ReviewsPage() {
  const qc = useQueryClient();
  const [filterStatus, setFilterStatus] = useState('');
  const [activeId, setActiveId] = useState<string | null>(null);
  const [notes, setNotes] = useState('');
  const [owner, setOwner] = useState('');
  const [overrideClass, setOverrideClass] = useState('');
  const [overrideReason, setOverrideReason] = useState('');

  const query = useQuery({
    queryKey: ['reviews', filterStatus],
    queryFn: () => api.listReviews(filterStatus || undefined),
  });
  const feedbackQuery = useQuery({ queryKey: ['feedback-report'], queryFn: api.feedbackReport });

  const actionMut = useMutation({
    mutationFn: (vars: { id: string; body: Record<string, unknown> }) => api.actOnReview(vars.id, vars.body),
    onSuccess: () => {
      setNotes('');
      setOverrideClass('');
      setOverrideReason('');
      setActiveId(null);
      void qc.invalidateQueries({ queryKey: ['reviews'] });
      void qc.invalidateQueries({ queryKey: ['feedback-report'] });
      void qc.invalidateQueries({ queryKey: ['overview'] });
      void qc.invalidateQueries({ queryKey: ['leads'] });
    },
  });

  if (query.isLoading) return <LoadingState label="Loading human review queue..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const items = query.data!.items;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Human Review Queue</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Escalated complaints, legal threats, human requests, identity conflicts, low-confidence leads, and model failures.
          </p>
        </div>
        <select
          aria-label="Filter handovers by status"
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="OPEN">Open</option>
          <option value="ACCEPTED">Accepted</option>
          <option value="RESOLVED">Resolved</option>
          <option value="CLOSED">Closed</option>
        </select>
      </div>

      {/* Feedback loop summary banner */}
      {feedbackQuery.data && (
        <Card className="flex flex-wrap items-center justify-between gap-4 bg-indigo-50/40 px-5 py-3.5 text-xs">
          <div className="flex flex-wrap gap-6">
            <div>
              <span className="text-slate-500">Feedback Entries:</span>{' '}
              <strong className="tabular-nums text-slate-900">{feedbackQuery.data.total_feedback_entries}</strong>
            </div>
            <div>
              <span className="text-slate-500">Accepted Handovers:</span>{' '}
              <strong className="tabular-nums text-emerald-700">{feedbackQuery.data.accepted_handovers}</strong>
            </div>
            <div>
              <span className="text-slate-500">AI vs Human Disagreements:</span>{' '}
              <strong className="tabular-nums text-amber-700">{feedbackQuery.data.disagreement_count}</strong>
            </div>
          </div>
          <span className="text-[11px] text-slate-500">{feedbackQuery.data.note}</span>
        </Card>
      )}

      {items.length === 0 ? (
        <EmptyState
          title="Review queue is empty"
          description="Sensitive enquiries, low-confidence scores, and conflicting identities will appear here automatically."
        />
      ) : (
        <div className="space-y-4">
          {items.map((h) => {
            const isExpanded = activeId === h.id;
            return (
              <Card key={h.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge value={h.priority} />
                      <StatusBadge value={h.status} />
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium uppercase text-slate-700">
                        {h.category.replace(/_/g, ' ')}
                      </span>
                      <Link to={`/leads/${h.lead_id}`} className="text-sm font-semibold text-indigo-700 hover:underline">
                        {h.lead_name}
                      </Link>
                      <ClassBadge value={h.classification} />
                    </div>
                    <p className="text-sm text-slate-800">{h.escalation_reason}</p>
                    <p className="text-xs text-slate-500">
                      <strong>Recommended next action:</strong> {h.recommended_next_action}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      Score: {h.score}/100 &bull; Confidence: {h.confidence.toFixed(2)} &bull; Owner: {h.assigned_owner || 'Unassigned'} &bull; {formatDateTime(h.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => actionMut.mutate({ id: h.id, body: { action: 'accept', reviewer: 'Sales Reviewer' } })}
                      className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                    >
                      Accept
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveId(isExpanded ? null : h.id)}
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {isExpanded ? 'Hide Details' : 'Review & Resolve'}
                    </button>
                  </div>
                </div>

                {h.resolution_notes && (
                  <div className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-700">
                    <strong>Notes:</strong> {h.resolution_notes}
                  </div>
                )}

                {isExpanded && (
                  <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
                    <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                      <div className="mb-1 font-semibold text-slate-600">Original Snapshot</div>
                      <p className="whitespace-pre-wrap">
                        {String((h.snapshot as { original_message?: string }).original_message || '—')}
                      </p>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-3">
                      <input
                        type="text"
                        value={owner}
                        onChange={(e) => setOwner(e.target.value)}
                        placeholder="Assign owner..."
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                      />
                      <select
                        value={overrideClass}
                        onChange={(e) => setOverrideClass(e.target.value)}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                      >
                        <option value="">No classification override</option>
                        <option value="HOT">Override &rarr; HOT</option>
                        <option value="WARM">Override &rarr; WARM</option>
                        <option value="COLD">Override &rarr; COLD</option>
                      </select>
                      <input
                        type="text"
                        value={overrideReason}
                        onChange={(e) => setOverrideReason(e.target.value)}
                        placeholder="Override reason (if overriding)..."
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                      />
                    </div>
                    <textarea
                      rows={2}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Reviewer notes and action taken..."
                      className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={actionMut.isPending}
                        onClick={() =>
                          actionMut.mutate({
                            id: h.id,
                            body: {
                              action: 'resolve',
                              reviewer: 'Sales Reviewer',
                              assigned_owner: owner || undefined,
                              notes: notes || undefined,
                              override_classification: overrideClass || undefined,
                              override_reason: overrideReason || undefined,
                            },
                          })
                        }
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                      >
                        Mark Resolved
                      </button>
                      <button
                        type="button"
                        disabled={actionMut.isPending}
                        onClick={() =>
                          actionMut.mutate({
                            id: h.id,
                            body: {
                              action: 'close',
                              reviewer: 'Sales Reviewer',
                              notes: notes || undefined,
                            },
                          })
                        }
                        className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Close Lead
                      </button>
                    </div>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
