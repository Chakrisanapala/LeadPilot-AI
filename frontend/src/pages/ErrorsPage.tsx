import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { Card, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime } from '../utils/format';

export function ErrorsPage() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ['errors'], queryFn: () => api.listErrors() });

  const retryMut = useMutation({
    mutationFn: api.retryError,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['errors'] }),
  });

  const ignoreMut = useMutation({
    mutationFn: api.ignoreError,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['errors'] }),
  });

  if (query.isLoading) return <LoadingState label="Loading error queue..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const { counts, items } = query.data!;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Error Queue &amp; Recovery</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Failures from LLM timeouts, malformed JSON, delivery outages, calendar failures, or database writes with idempotent manual retry.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card className="p-4">
          <div className="text-xs text-slate-500">Unresolved</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-red-700">{counts.unresolved}</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-slate-500">Recovered</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-emerald-700">{counts.recovered}</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-slate-500">Ignored</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-600">{counts.ignored}</div>
        </Card>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="Error queue is clean"
          description="No workflow, provider, delivery, or persistence failures have been recorded."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 font-medium text-slate-600">
                <tr>
                  <th className="px-4 py-3">Category / Step</th>
                  <th className="px-3 py-3">Sanitized Error</th>
                  <th className="px-3 py-3">Retries</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Last Attempt</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((job) => (
                  <tr key={job.id}>
                    <td className="px-4 py-3">
                      <div className="font-mono font-semibold text-slate-900">{job.error_category}</div>
                      <div className="text-[11px] text-slate-500">{job.failed_step}</div>
                    </td>
                    <td className="max-w-md px-3 py-3 text-slate-700">{job.sanitized_error}</td>
                    <td className="px-3 py-3 tabular-nums">{job.retry_count} / {job.max_retries}</td>
                    <td className="px-3 py-3"><StatusBadge value={job.resolution_status} /></td>
                    <td className="px-3 py-3 whitespace-nowrap text-slate-500">{formatDateTime(job.last_attempt_at)}</td>
                    <td className="px-4 py-3 text-right">
                      {job.resolution_status === 'UNRESOLVED' && (
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => retryMut.mutate(job.id)}
                            className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2.5 py-1 text-white hover:bg-indigo-700"
                          >
                            <RefreshCw className="h-3 w-3" /> Retry
                          </button>
                          <button
                            type="button"
                            onClick={() => ignoreMut.mutate(job.id)}
                            className="rounded-md border border-slate-200 px-2.5 py-1 text-slate-600 hover:bg-slate-50"
                          >
                            Ignore
                          </button>
                        </div>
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
