import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import { Card, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime } from '../utils/format';

export function LogsPage() {
  const [traceFilter, setTraceFilter] = useState('');
  const [outcomeFilter, setOutcomeFilter] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ['logs', traceFilter, outcomeFilter],
    queryFn: () =>
      api.listLogs({
        trace_id: traceFilter || undefined,
        outcome: outcomeFilter || undefined,
      }),
  });

  if (query.isLoading) return <LoadingState label="Loading masked audit logs..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const items = query.data!.items;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Activity &amp; Audit Logs</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Structured execution traces with masked PII, prompt versions, model IDs, decisions, and durations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={traceFilter}
            onChange={(e) => setTraceFilter(e.target.value)}
            placeholder="Filter trace ID..."
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-mono text-xs"
          />
          <select
            aria-label="Filter logs by outcome"
            value={outcomeFilter}
            onChange={(e) => setOutcomeFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs"
          >
            <option value="">All outcomes</option>
            <option value="OK">OK</option>
            <option value="WARN">WARN</option>
            <option value="ERROR">ERROR</option>
            <option value="BLOCKED">BLOCKED</option>
          </select>
        </div>
      </div>

      {items.length === 0 ? (
        <EmptyState title="No audit logs yet" description="Run a workflow in the Lead Simulator to inspect trace records." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 font-medium text-slate-600">
                <tr>
                  <th className="px-4 py-3">Trace ID</th>
                  <th className="px-3 py-3">Node / Action</th>
                  <th className="px-3 py-3">Model / Prompt</th>
                  <th className="px-3 py-3">Decision</th>
                  <th className="px-3 py-3">Duration</th>
                  <th className="px-3 py-3">Outcome</th>
                  <th className="px-4 py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((log) => (
                  <>
                    <tr
                      key={log.id}
                      onClick={() => setExpandedId(expandedId === log.id ? null : log.id)}
                      className="cursor-pointer hover:bg-slate-50"
                    >
                      <td className="px-4 py-3 font-mono text-indigo-700">{log.trace_id.slice(0, 12)}</td>
                      <td className="px-3 py-3">
                        <div className="font-medium text-slate-900">{log.workflow_node}</div>
                        <div className="text-[11px] text-slate-500">{log.action}</div>
                      </td>
                      <td className="px-3 py-3 font-mono text-[11px] text-slate-600">
                        <div>{log.model_identifier || '—'}</div>
                        <div className="text-slate-400">{log.prompt_version || ''}</div>
                      </td>
                      <td className="px-3 py-3 font-medium text-slate-800">{log.decision || '—'}</td>
                      <td className="px-3 py-3 tabular-nums text-slate-600">{log.duration_ms.toFixed(1)} ms</td>
                      <td className="px-3 py-3"><StatusBadge value={log.outcome} /></td>
                      <td className="px-4 py-3 whitespace-nowrap text-slate-500">{formatDateTime(log.created_at)}</td>
                    </tr>
                    {expandedId === log.id && (
                      <tr key={`${log.id}-exp`} className="bg-slate-50">
                        <td colSpan={7} className="p-4">
                          <div className="grid gap-3 md:grid-cols-2">
                            <div>
                              <div className="mb-1 font-semibold text-slate-700">Sanitized Input</div>
                              <pre className="max-h-48 overflow-auto rounded-lg bg-slate-900 p-2.5 text-[11px] text-slate-100">
                                {JSON.stringify(log.sanitized_input, null, 2)}
                              </pre>
                            </div>
                            <div>
                              <div className="mb-1 font-semibold text-slate-700">Validated Output &amp; Signals</div>
                              <pre className="max-h-48 overflow-auto rounded-lg bg-slate-900 p-2.5 text-[11px] text-slate-100">
                                {JSON.stringify({ signals: log.scoring_signals, output: log.validated_output }, null, 2)}
                              </pre>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
