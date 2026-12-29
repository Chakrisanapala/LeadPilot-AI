import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Database, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import {
  Button,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,
  SkeletonLoader,
  StatusBadge,
  priorityTone,
  useToast,
} from '../components/ui';
import { formatBudget, formatService } from '../utils/format';
import {
  formatReviewCategory,
  formatSourceLabel,
  formatUrgencyLabel,
  isPendingHandoverStatus,
} from '../utils/plainLanguage';
import type { HandoverItem, LeadDetail, LeadSummary } from '../types/api';

function extractSnapshotNeed(item: HandoverItem): string {
  const snap = item.snapshot as {
    extracted_data?: { business_need?: string | null; service_category?: string | null };
    original_message?: string | null;
  };
  if (snap?.extracted_data?.business_need) return snap.extracted_data.business_need;
  if (snap?.extracted_data?.service_category) return formatService(snap.extracted_data.service_category);
  if (snap?.original_message) return snap.original_message;
  return '—';
}

function extractSnapshotBudget(item: HandoverItem): string {
  const ext = (item.snapshot as {
    extracted_data?: { budget_min?: number | null; budget_max?: number | null; currency?: string | null };
  })?.extracted_data;
  if (!ext || (ext.budget_min == null && ext.budget_max == null)) return 'Not stated';
  return formatBudget(ext.budget_min, ext.budget_max, ext.currency);
}

function extractSnapshotSource(item: HandoverItem): string {
  const sources = (item.snapshot as { sources?: string[] })?.sources;
  if (Array.isArray(sources) && sources.length > 0) {
    return formatSourceLabel(sources[0]);
  }
  return 'Unknown source';
}

export function OverviewPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { notify } = useToast();

  const overviewQuery = useQuery({
    queryKey: ['overview'],
    queryFn: api.overview,
  });

  // Same query key and OPEN/ACCEPTED definition as AppLayout sidebar count.
  const reviewsQuery = useQuery({
    queryKey: ['reviews', ''],
    queryFn: () => api.listReviews(),
  });

  // Cap hot lead rows to 8 (matching approved plan for parallel getLead(id) detail reads).
  const hotLeadsQuery = useQuery({
    queryKey: ['leads', 'today-hot'],
    queryFn: () =>
      api.listLeads({
        classification: 'HOT',
        sort_by: 'score',
        sort_dir: 'desc',
        page: 1,
        page_size: 8,
      }),
  });

  const hotLeads: LeadSummary[] = hotLeadsQuery.data?.items ?? [];

  const hotDetailQueries = useQueries({
    queries: hotLeads.map((lead) => ({
      queryKey: ['lead', lead.id],
      queryFn: () => api.getLead(lead.id),
      staleTime: 30000,
      retry: 1,
    })),
  });

  const loadDemoMut = useMutation({
    mutationFn: api.loadDemo,
    onSuccess: (res) => {
      notify(
        `Loaded ${res.loaded} synthetic demo lead${res.loaded === 1 ? '' : 's'} (${res.skipped_idempotent} skipped as duplicates).`,
        'success'
      );
      void qc.invalidateQueries();
    },
    onError: (err: Error) => {
      notify(`Could not load demo data: ${err.message}`, 'error');
    },
  });

  const isLoading = overviewQuery.isLoading || reviewsQuery.isLoading || hotLeadsQuery.isLoading;
  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Today"
          description="See which enquiries need a response now and why."
        />
        <SkeletonLoader rows={6} label="Loading today's queue" />
      </div>
    );
  }

  const firstError = overviewQuery.error || reviewsQuery.error || hotLeadsQuery.error;
  if (firstError) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Today"
          description="See which enquiries need a response now and why."
        />
        <ErrorState
          message={firstError.message}
          onRetry={() => {
            void overviewQuery.refetch();
            void reviewsQuery.refetch();
            void hotLeadsQuery.refetch();
          }}
        />
      </div>
    );
  }

  const overview = overviewQuery.data!;
  const m = overview.metrics;

  const pendingReviews = (reviewsQuery.data?.items ?? []).filter((r) =>
    isPendingHandoverStatus(r.status)
  );

  // Format chart source labels cleanly ("Instagram (simulated)" instead of raw name)
  const sourceChartData = overview.by_source.map((d) => ({
    name: formatSourceLabel(d.name),
    value: d.value,
  }));

  const refreshAll = () => {
    void overviewQuery.refetch();
    void reviewsQuery.refetch();
    void hotLeadsQuery.refetch();
  };

  const hasAnyAttention = pendingReviews.length > 0 || hotLeads.length > 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Today"
        description="See which enquiries need a response now and why."
        actions={
          <Button variant="secondary" size="sm" onClick={refreshAll}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {m.total_leads === 0 ? (
        <EmptyState
          title="No enquiries captured yet"
          description="Run a sample enquiry in Lead Simulator, or load synthetic demo leads below to inspect how Today works."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button variant="primary" onClick={() => navigate('/simulator')}>
                Open Lead Simulator
              </Button>
              <Button
                variant="secondary"
                loading={loadDemoMut.isPending}
                onClick={() => loadDemoMut.mutate()}
              >
                <Database className="h-4 w-4" aria-hidden="true" />
                Load synthetic demo data
              </Button>
            </div>
          }
        />
      ) : (
        <>
          {/* Primary action list: Needs your attention */}
          <section aria-labelledby="attention-heading" className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="attention-heading" className="text-[18px] font-semibold text-[#101828]">
                Needs your attention
              </h2>
              <span className="text-[12px] font-normal text-[#475467] tabular-nums">
                {pendingReviews.length} pending review{pendingReviews.length === 1 ? '' : 's'} &middot;{' '}
                {hotLeads.length} hot lead{hotLeads.length === 1 ? '' : 's'}
              </span>
            </div>

            {!hasAnyAttention ? (
              <Panel className="px-5 py-8 text-center">
                <p className="text-[14px] font-medium text-[#101828]">All caught up</p>
                <p className="mt-1 text-[14px] text-[#475467]">
                  There are no pending human reviews or hot leads waiting right now.
                </p>
              </Panel>
            ) : (
              <Panel className="overflow-hidden">
                {/* Pending human reviews */}
                {pendingReviews.length > 0 && (
                  <div>
                    <div className="flex items-center justify-between border-b border-[#E4E7EC] bg-[#F9FAFB] px-4 py-2">
                      <h3 className="text-[12px] font-semibold text-[#475467]">
                        Pending human review ({pendingReviews.length})
                      </h3>
                      <Link
                        to="/reviews"
                        className="text-[12px] font-medium text-[#175CD3] hover:text-[#1849A9] hover:underline"
                      >
                        Open review queue
                      </Link>
                    </div>
                    <ul className="divide-y divide-[#E4E7EC]">
                      {pendingReviews.map((item) => {
                        const urgencyTone =
                          item.priority.toUpperCase() === 'HIGH'
                            ? 'hot'
                            : item.priority.toUpperCase() === 'MEDIUM'
                              ? 'warm'
                              : 'cold';
                        return (
                          <li
                            key={item.id}
                            className="flex flex-col gap-3 px-4 py-3.5 hover:bg-[#F9FAFB] md:flex-row md:items-center md:justify-between md:gap-4"
                          >
                            <div className="min-w-0 w-full flex-1 space-y-1">
                              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                                <Link
                                  to={`/leads/${item.lead_id}`}
                                  className="text-[14px] font-semibold text-[#101828] hover:text-[#175CD3] hover:underline"
                                >
                                  {item.lead_name}
                                </Link>
                                <StatusBadge tone={urgencyTone} label={formatUrgencyLabel(item.priority)} />
                                <StatusBadge tone="neutral" label={formatReviewCategory(item.category)} />
                                <span className="text-[12px] text-[#475467]">
                                  {extractSnapshotSource(item)}
                                </span>
                              </div>
                              <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-[#475467]">
                                <span className="min-w-0 max-w-full break-words">
                                  <strong className="font-medium text-[#344054]">Need:</strong>{' '}
                                  {extractSnapshotNeed(item)}
                                </span>
                                <span className="tabular-nums whitespace-nowrap">
                                  <strong className="font-medium text-[#344054]">Budget:</strong>{' '}
                                  {extractSnapshotBudget(item)}
                                </span>
                                <span className="tabular-nums whitespace-nowrap">
                                  <strong className="font-medium text-[#344054]">Score:</strong>{' '}
                                  {item.score > 0 ? `${item.score}/100` : 'Not scored'}
                                </span>
                              </div>
                              <p className="break-words text-[14px] text-[#475467]">{item.escalation_reason}</p>
                            </div>
                            <div className="shrink-0">
                              <Button
                                variant="primary"
                                size="sm"
                                className="w-full md:w-auto"
                                onClick={() => navigate('/reviews')}
                              >
                                Review
                              </Button>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}

                {/* Hot leads */}
                {hotLeads.length > 0 && (
                  <div className={pendingReviews.length > 0 ? 'border-t border-[#E4E7EC]' : ''}>
                    <div className="flex items-center justify-between border-b border-[#E4E7EC] bg-[#F9FAFB] px-4 py-2">
                      <h3 className="text-[12px] font-semibold text-[#475467]">
                        Hot leads ({hotLeads.length}
                        {(hotLeadsQuery.data?.total ?? 0) > hotLeads.length
                          ? ` of ${hotLeadsQuery.data!.total}`
                          : ''}
                        )
                      </h3>
                      <Link
                        to="/leads?classification=HOT"
                        className="text-[12px] font-medium text-[#175CD3] hover:text-[#1849A9] hover:underline"
                      >
                        View all hot leads
                      </Link>
                    </div>
                    <ul className="divide-y divide-[#E4E7EC]">
                      {hotLeads.map((lead, idx) => {
                        const detailQuery = hotDetailQueries[idx];
                        const detail: LeadDetail | undefined = detailQuery?.isSuccess
                          ? detailQuery.data
                          : undefined;
                        // Fallback cleanly to business_need if getLead(id) failed or hasn't returned yet
                        const reason =
                          detail?.score_reason ||
                          lead.business_need ||
                          formatService(lead.service_category);
                        const needsReply = [
                          'BOOKING_IN_PROGRESS',
                          'AWAITING_REPLY',
                          'FOLLOWUP_SENT',
                          'FOLLOWUP_SCHEDULED',
                        ].includes(lead.status);

                        return (
                          <li
                            key={lead.id}
                            className="flex flex-col gap-3 px-4 py-3.5 hover:bg-[#F9FAFB] md:flex-row md:items-center md:justify-between md:gap-4"
                          >
                            <div className="min-w-0 w-full flex-1 space-y-1">
                              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                                <Link
                                  to={`/leads/${lead.id}`}
                                  className="text-[14px] font-semibold text-[#101828] hover:text-[#175CD3] hover:underline"
                                >
                                  {lead.name || lead.instagram_username || 'Unnamed lead'}
                                </Link>
                                <StatusBadge tone={priorityTone(lead.classification)} label="Hot" />
                                <span className="text-[12px] text-[#475467] break-words">
                                  {lead.company ? `${lead.company} · ` : ''}
                                  {formatSourceLabel(lead.primary_source)}
                                </span>
                              </div>
                              <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-[#475467]">
                                <span className="min-w-0 max-w-full break-words">
                                  <strong className="font-medium text-[#344054]">Need:</strong>{' '}
                                  {lead.business_need || formatService(lead.service_category)}
                                </span>
                                <span className="tabular-nums whitespace-nowrap">
                                  <strong className="font-medium text-[#344054]">Budget:</strong>{' '}
                                  {formatBudget(lead.budget_min, lead.budget_max, lead.currency)}
                                </span>
                                <span className="tabular-nums whitespace-nowrap">
                                  <strong className="font-medium text-[#344054]">Score:</strong>{' '}
                                  {lead.score}/100
                                </span>
                              </div>
                              <p className="break-words text-[14px] text-[#475467]">{reason}</p>
                            </div>
                            <div className="shrink-0">
                              {needsReply ? (
                                <Button
                                  variant="primary"
                                  size="sm"
                                  className="w-full md:w-auto"
                                  onClick={() => navigate(`/conversations?lead=${lead.id}`)}
                                >
                                  Reply
                                </Button>
                              ) : (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  className="w-full md:w-auto"
                                  onClick={() => navigate(`/leads/${lead.id}`)}
                                >
                                  Open
                                </Button>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
              </Panel>
            )}
          </section>

          {/* Compact single strip of counts */}
          <Panel>
            <dl className="grid grid-cols-2 divide-y divide-[#E4E7EC] sm:grid-cols-3 lg:grid-cols-6 lg:divide-y-0 lg:divide-x">
              {[
                { label: 'Total leads', value: m.total_leads },
                { label: 'Hot', value: m.hot_leads },
                { label: 'Warm', value: m.warm_leads },
                { label: 'Cold', value: m.cold_leads },
                { label: 'Pending review', value: pendingReviews.length },
                { label: 'Meetings booked', value: m.meetings_booked },
              ].map((stat) => (
                <div key={stat.label} className="px-4 py-3">
                  <dt className="text-[12px] font-medium text-[#475467]">{stat.label}</dt>
                  <dd className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#101828]">
                    {stat.value}
                  </dd>
                </div>
              ))}
            </dl>
          </Panel>

          {/* Source & 7-day activity charts only (no donut, no funnel) */}
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel className="p-5">
              <h2 className="text-[16px] font-semibold text-[#101828]">Leads by source</h2>
              <p className="mt-0.5 text-[12px] text-[#475467]">
                Unique enquiries grouped by channel (duplicates merged).
              </p>
              <div className="mt-4 h-56">
                {sourceChartData.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-[14px] text-[#475467]">
                    No source data yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={sourceChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E4E7EC" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475467' }} axisLine={{ stroke: '#E4E7EC' }} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475467' }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#FFFFFF',
                          borderColor: '#E4E7EC',
                          borderRadius: '6px',
                          fontSize: '12px',
                        }}
                      />
                      <Bar isAnimationActive={false} dataKey="value" name="Leads" fill="#175CD3" radius={[4, 4, 0, 0]} maxBarSize={56} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </Panel>

            <Panel className="p-5">
              <h2 className="text-[16px] font-semibold text-[#101828]">Activity (last 7 days)</h2>
              <p className="mt-0.5 text-[12px] text-[#475467]">
                New enquiries created per day (UTC).
              </p>
              <div className="mt-4 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={overview.activity_over_time}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E4E7EC" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#475467' }} axisLine={{ stroke: '#E4E7EC' }} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475467' }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E4E7EC',
                        borderRadius: '6px',
                        fontSize: '12px',
                      }}
                    />
                    <Line
                      isAnimationActive={false}
                      type="monotone"
                      dataKey="leads"
                      name="New leads"
                      stroke="#175CD3"
                      strokeWidth={2}
                      dot={{ r: 3.5, fill: '#175CD3' }}
                      activeDot={{ r: 5 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Panel>
          </div>

          {/* Secondary demo-data control */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E4E7EC] pt-4 text-[12px] text-[#475467]">
            <span>
              Using synthetic enquiries for demonstration. Re-running skips existing event IDs safely.
            </span>
            <Button
              variant="secondary"
              size="sm"
              loading={loadDemoMut.isPending}
              onClick={() => loadDemoMut.mutate()}
            >
              <Database className="h-3.5 w-3.5" aria-hidden="true" />
              Load synthetic demo data
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
