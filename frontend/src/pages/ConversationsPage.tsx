import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { Send } from 'lucide-react';
import { api } from '../services/api';
import { Card, ClassBadge, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime } from '../utils/format';

export function ConversationsPage() {
  const [searchParams] = useSearchParams();
  const qc = useQueryClient();
  const [selectedLeadId, setSelectedLeadId] = useState<string>(searchParams.get('lead') || '');
  const [replyText, setReplyText] = useState('');
  const [lastOutcome, setLastOutcome] = useState<string | null>(null);

  const listQuery = useQuery({ queryKey: ['conversations'], queryFn: api.listConversations });

  useEffect(() => {
    if (!selectedLeadId && listQuery.data?.items.length) {
      setSelectedLeadId(listQuery.data.items[0].lead_id);
    }
  }, [listQuery.data, selectedLeadId]);

  const threadQuery = useQuery({
    queryKey: ['conversation', selectedLeadId],
    queryFn: () => api.getConversation(selectedLeadId),
    enabled: Boolean(selectedLeadId),
  });

  const replyMut = useMutation({
    mutationFn: () => api.replyLead(selectedLeadId, replyText.trim()),
    onSuccess: (res) => {
      setReplyText('');
      setLastOutcome(`Processed reply -> route=${res.route}, status=${res.status}, score=${res.score ?? '—'}`);
      void qc.invalidateQueries({ queryKey: ['conversation', selectedLeadId] });
      void qc.invalidateQueries({ queryKey: ['conversations'] });
      void qc.invalidateQueries({ queryKey: ['meetings'] });
      void qc.invalidateQueries({ queryKey: ['overview'] });
    },
    onError: (err: Error) => setLastOutcome(`Error: ${err.message}`),
  });

  if (listQuery.isLoading) return <LoadingState label="Loading conversations..." />;
  if (listQuery.isError) return <ErrorState message={listQuery.error.message} onRetry={() => void listQuery.refetch()} />;

  const items = listQuery.data!.items;

  if (items.length === 0) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-slate-900">Conversations</h1>
        <EmptyState
          title="No conversations yet"
          description="Submit a lead in the Lead Simulator or load demo data to test clarification replies and multi-turn consultation booking."
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Conversations</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Simulate customer replies to resume persisted LangGraph conversations (clarification, rescoring, booking, or opt-out).
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="max-h-[640px] overflow-y-auto divide-y divide-slate-100">
          {items.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => {
                setSelectedLeadId(c.lead_id);
                setLastOutcome(null);
              }}
              className={`w-full px-4 py-3 text-left transition-colors hover:bg-slate-50 ${
                selectedLeadId === c.lead_id ? 'bg-indigo-50/70' : ''
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-medium text-slate-900">{c.lead_name}</span>
                <ClassBadge value={c.classification} />
              </div>
              <p className="mt-1 line-clamp-1 text-xs text-slate-500">{c.last_message || 'No messages'}</p>
              <div className="mt-1.5 flex items-center justify-between gap-2">
                <StatusBadge value={c.status} />
                <span className="text-[11px] text-slate-400">{c.message_count} msgs</span>
              </div>
            </button>
          ))}
        </Card>

        <Card className="flex min-h-[520px] flex-col lg:col-span-2">
          {threadQuery.isLoading || !threadQuery.data ? (
            <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-500">
              Select a conversation to view messages.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3.5">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-slate-900">
                      {threadQuery.data.lead.name || threadQuery.data.lead.instagram_username || 'Lead'}
                    </h2>
                    <ClassBadge value={threadQuery.data.lead.classification} />
                    <StatusBadge value={threadQuery.data.lead.status} />
                  </div>
                  <p className="text-xs text-slate-500">
                    Score: <strong className="tabular-nums">{threadQuery.data.lead.score}</strong> &bull; Awaiting:{' '}
                    {threadQuery.data.conversation.awaiting_type || 'none'}
                  </p>
                </div>
              </div>

              <div className="flex-1 space-y-3 overflow-y-auto p-5">
                {threadQuery.data.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`flex flex-col ${m.direction === 'inbound' ? 'items-start' : 'items-end'}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-xl px-4 py-2.5 text-xs ${
                        m.direction === 'inbound'
                          ? 'border border-slate-200 bg-slate-50 text-slate-800'
                          : 'bg-indigo-600 text-white'
                      }`}
                    >
                      <div className="mb-1 flex items-center justify-between gap-3 text-[10px] opacity-80">
                        <span className="font-semibold uppercase">{m.sender_type}</span>
                        <span>{m.delivery_status}</span>
                      </div>
                      <p className="whitespace-pre-wrap leading-relaxed">{m.body}</p>
                    </div>
                    <span className="mt-0.5 text-[10px] text-slate-400">{formatDateTime(m.created_at)}</span>
                  </div>
                ))}
              </div>

              {threadQuery.data.conversation.awaiting_type === 'booking_slot' && (
                <div className="border-t border-emerald-100 bg-emerald-50/60 px-5 py-2 text-xs text-emerald-800">
                  Tip: Reply <strong>&ldquo;Option 1&rdquo;</strong>, <strong>&ldquo;2&rdquo;</strong>, or a slot label to test atomic consultation booking.
                </div>
              )}

              <div className="border-t border-slate-200 p-4">
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && replyText.trim()) replyMut.mutate();
                    }}
                    placeholder="Type simulated customer reply (e.g. 'Budget is 1.5 lakh', 'Option 1', or 'STOP')..."
                    className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-500"
                  />
                  <button
                    type="button"
                    disabled={!replyText.trim() || replyMut.isPending}
                    onClick={() => replyMut.mutate()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" /> Send Reply
                  </button>
                </div>
                {lastOutcome && <p className="mt-2 text-xs text-slate-600">{lastOutcome}</p>}
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
