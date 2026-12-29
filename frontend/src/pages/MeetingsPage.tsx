import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { CalendarDays } from 'lucide-react';
import { api } from '../services/api';
import { Card, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime } from '../utils/format';

export function MeetingsPage() {
  const qc = useQueryClient();
  const meetingsQuery = useQuery({ queryKey: ['meetings'], queryFn: api.listMeetings });
  const slotsQuery = useQuery({ queryKey: ['open-slots'], queryFn: api.openSlots });

  const cancelMut = useMutation({
    mutationFn: (id: string) => api.cancelMeeting(id, 'Cancelled from dashboard'),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['meetings'] });
      void qc.invalidateQueries({ queryKey: ['open-slots'] });
      void qc.invalidateQueries({ queryKey: ['overview'] });
    },
  });

  if (meetingsQuery.isLoading) return <LoadingState label="Loading consultation bookings..." />;
  if (meetingsQuery.isError) return <ErrorState message={meetingsQuery.error.message} onRetry={() => void meetingsQuery.refetch()} />;

  const items = meetingsQuery.data!.items;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Meetings &amp; Consultation Slots</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Calendar adapter: <strong className="capitalize text-slate-700">{meetingsQuery.data!.calendar_adapter}</strong> (double-booking prevented via DB uniqueness lock).
        </p>
      </div>

      {/* Next available slots */}
      {slotsQuery.data && (
        <Card className="p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <CalendarDays className="h-4 w-4 text-indigo-600" />
            Next Open Slots ({slotsQuery.data.timezone}, {slotsQuery.data.calendar_mode})
          </div>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
            {slotsQuery.data.slots.map((s) => (
              <div key={s.slot_key} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                <div className="font-semibold text-indigo-700">Option {s.index}</div>
                <div className="mt-0.5 text-slate-700">{s.label}</div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {items.length === 0 ? (
        <EmptyState
          title="No consultations booked yet"
          description="Submit a Hot lead in the Lead Simulator, then open Conversations and reply 'Option 1' to test atomic consultation booking."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
                <tr>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-3 py-3">Lead</th>
                  <th className="px-3 py-3">Slot Time</th>
                  <th className="px-3 py-3">Platform / Mode</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-900">
                      {b.booking_reference}
                    </td>
                    <td className="px-3 py-3">
                      <Link to={`/leads/${b.lead_id}`} className="font-medium text-indigo-700 hover:underline">
                        {b.lead_name}
                      </Link>
                      <div className="text-xs text-slate-500">{b.company || '—'}</div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-700">
                      <div>{formatDateTime(b.slot_start_utc)}</div>
                      <div className="text-[11px] text-slate-400">{b.timezone}</div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-600">
                      <div>{b.platform}</div>
                      <div className="text-[11px] capitalize text-slate-400">
                        {b.calendar_mode} {b.meeting_link ? '' : '• no live Meet URL'}
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <StatusBadge value={b.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      {b.status !== 'CANCELLED' && (
                        <button
                          type="button"
                          onClick={() => cancelMut.mutate(b.id)}
                          className="rounded-md border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-red-50 hover:text-red-700"
                        >
                          Cancel &amp; Free Slot
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
