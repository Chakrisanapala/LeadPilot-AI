import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, Database, PlaySquare, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { Card, ClassBadge, SourcePill, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime, formatService } from '../utils/format';

const DIST_COLORS: Record<string, string> = {
  HOT: '#059669',
  WARM: '#d97706',
  COLD: '#64748b',
};

export function OverviewPage() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ['overview'], queryFn: api.overview });

  const loadDemoMut = useMutation({
    mutationFn: api.loadDemo,
    onSuccess: () => {
      void qc.invalidateQueries();
    },
  });

  if (query.isLoading) return <LoadingState label="Loading sales operations overview..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const data = query.data!;
  const m = data.metrics;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Operations Overview</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Real-time metrics derived directly from the LeadPilot AI database.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button
            type="button"
            disabled={loadDemoMut.isPending}
            onClick={() => loadDemoMut.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Database className="h-3.5 w-3.5" />
            {loadDemoMut.isPending ? 'Loading...' : 'Load Synthetic Demo Data'}
          </button>
        </div>
      </div>

      {loadDemoMut.isSuccess && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          Loaded {loadDemoMut.data.loaded} new synthetic lead(s) ({loadDemoMut.data.skipped_idempotent} skipped via idempotency).
        </div>
      )}

      {m.total_leads === 0 ? (
        <EmptyState
          title="No leads captured yet"
          description="Load the synthetic demo dataset or submit a test enquiry in the Lead Simulator to see live scoring, routing, and funnel metrics."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                onClick={() => loadDemoMut.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
              >
                <Database className="h-4 w-4" /> Load Synthetic Demo Data
              </button>
              <Link
                to="/simulator"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                <PlaySquare className="h-4 w-4" /> Open Lead Simulator
              </Link>
            </div>
          }
        />
      ) : (
        <>
          {/* KPI grid */}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            {[
              { label: 'Total Unique Leads', value: m.total_leads, tone: 'text-slate-900' },
              { label: 'Hot Leads', value: m.hot_leads, tone: 'text-emerald-700' },
              { label: 'Warm Leads', value: m.warm_leads, tone: 'text-amber-700' },
              { label: 'Cold Leads', value: m.cold_leads, tone: 'text-slate-600' },
              { label: 'Pending Human Reviews', value: m.pending_reviews, tone: 'text-red-700' },
              { label: 'Meetings Booked', value: m.meetings_booked, tone: 'text-indigo-700' },
              { label: 'Follow-ups Scheduled', value: m.followups_scheduled, tone: 'text-slate-900' },
              { label: 'Duplicates Merged', value: m.duplicates_prevented, tone: 'text-indigo-700' },
              { label: 'Avg Qualification Time', value: `${m.avg_qualification_ms.toFixed(1)} ms`, tone: 'text-slate-900' },
              { label: 'Opted-Out Leads', value: m.opted_out_leads, tone: 'text-red-700' },
            ].map((kpi) => (
              <Card key={kpi.label} className="p-4">
                <div className="text-xs font-medium text-slate-500">{kpi.label}</div>
                <div className={`mt-2 text-2xl font-semibold tabular-nums ${kpi.tone}`}>{kpi.value}</div>
              </Card>
            ))}
          </div>

          {/* Charts Row */}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">Lead Distribution</h2>
              <div className="mt-3 h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.distribution}
                      dataKey="value"
                      nameKey="name"
                      innerRadius={48}
                      outerRadius={78}
                      paddingAngle={3}
                    >
                      {data.distribution.map((entry) => (
                        <Cell key={entry.name} fill={DIST_COLORS[entry.name] || '#94a3b8'} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 flex justify-center gap-4 text-xs">
                {data.distribution.map((d) => (
                  <span key={d.name} className="inline-flex items-center gap-1.5 text-slate-600">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: DIST_COLORS[d.name] }} />
                    {d.name}: <strong className="tabular-nums text-slate-900">{d.value}</strong>
                  </span>
                ))}
              </div>
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">Leads by Source</h2>
              <div className="mt-3 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_source}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                    <Tooltip />
                    <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">Lead Activity (Last 7 Days)</h2>
              <div className="mt-3 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.activity_over_time}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="leads" stroke="#4f46e5" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          {/* Qualification Funnel */}
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Qualification Funnel</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-5">
              {data.funnel.map((stage) => {
                const maxCount = Math.max(1, data.funnel[0]?.count || 1);
                const widthPct = Math.round((stage.count / maxCount) * 100);
                return (
                  <div key={stage.stage} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
                    <div className="text-xs text-slate-500">{stage.stage}</div>
                    <div className="mt-1 text-xl font-semibold tabular-nums text-slate-900">{stage.count}</div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                      <div className="h-full rounded-full bg-indigo-600" style={{ width: `${widthPct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>

          {/* Bottom Panels */}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Recent Incoming Leads</h2>
                <Link to="/leads" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700">
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs font-medium text-slate-500">
                      <th className="py-2 pr-3">Lead</th>
                      <th className="py-2 pr-3">Source</th>
                      <th className="py-2 pr-3">Service</th>
                      <th className="py-2 pr-3">Score</th>
                      <th className="py-2 pr-3">Class</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.recent_leads.map((lead) => (
                      <tr key={lead.id} className="hover:bg-slate-50">
                        <td className="py-2.5 pr-3">
                          <Link to={`/leads/${lead.id}`} className="font-medium text-slate-900 hover:text-indigo-600">
                            {lead.name || lead.instagram_username || 'Unnamed'}
                          </Link>
                          <div className="text-xs text-slate-500">{lead.company || '—'}</div>
                        </td>
                        <td className="py-2.5 pr-3">
                          <SourcePill source={lead.primary_source} />
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-600">{formatService(lead.service_category)}</td>
                        <td className="py-2.5 pr-3 font-medium tabular-nums text-slate-900">{lead.score}</td>
                        <td className="py-2.5 pr-3">
                          <ClassBadge value={lead.classification} />
                        </td>
                        <td className="py-2.5">
                          <StatusBadge value={lead.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <div className="space-y-4">
              <Card className="p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-900">Priority Review Tasks</h2>
                  <Link to="/reviews" className="text-xs font-medium text-indigo-600 hover:text-indigo-700">
                    Open queue
                  </Link>
                </div>
                <div className="mt-3 space-y-2.5">
                  {data.priority_reviews.length === 0 ? (
                    <p className="text-xs text-slate-500">No open human review tasks.</p>
                  ) : (
                    data.priority_reviews.map((r) => (
                      <Link
                        key={r.id}
                        to="/reviews"
                        className="block rounded-lg border border-slate-100 bg-slate-50/70 p-2.5 hover:border-indigo-200"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <StatusBadge value={r.priority} />
                          <span className="text-[11px] uppercase text-slate-500">{r.category.replace(/_/g, ' ')}</span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs text-slate-700">{r.escalation_reason}</p>
                      </Link>
                    ))
                  )}
                </div>
              </Card>

              <Card className="p-5">
                <h2 className="text-sm font-semibold text-slate-900">Recent Workflow Activity</h2>
                <div className="mt-3 space-y-2">
                  {data.recent_activity.slice(0, 5).map((a) => (
                    <div key={a.id} className="border-l-2 border-indigo-200 pl-2.5">
                      <div className="text-xs text-slate-800">{a.summary}</div>
                      <div className="text-[11px] text-slate-400">{formatDateTime(a.created_at)}</div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
