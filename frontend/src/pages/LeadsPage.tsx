import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowUpDown, Download, Search, X } from 'lucide-react';
import { api } from '../services/api';
import { Card, ClassBadge, SourcePill, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDateTime, formatService } from '../utils/format';

export function LeadsPage() {
  const [q, setQ] = useState('');
  const [source, setSource] = useState('');
  const [classification, setClassification] = useState('');
  const [status, setStatus] = useState('');
  const [minConf, setMinConf] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [sortBy, setSortBy] = useState('last_interaction_at');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ['leads', q, source, classification, status, minConf, dateFrom, sortBy, sortDir, page],
    queryFn: () =>
      api.listLeads({
        q: q || undefined,
        source: source || undefined,
        classification: classification || undefined,
        status: status || undefined,
        min_confidence: minConf ? Number(minConf) : undefined,
        date_from: dateFrom || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 15,
      }),
  });

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
    setPage(1);
  };

  const clearFilters = () => {
    setQ('');
    setSource('');
    setClassification('');
    setStatus('');
    setMinConf('');
    setDateFrom('');
    setPage(1);
  };

  const hasFilters = Boolean(q || source || classification || status || minConf || dateFrom);
  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / 15));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Leads CRM</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Searchable, deduplicated lead database with explainable scores and full audit history.
          </p>
        </div>
        <a
          href={api.exportLeadsUrl({
            q: q || undefined,
            source: source || undefined,
            classification: classification || undefined,
            status: status || undefined,
          })}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Download className="h-3.5 w-3.5" /> Export CSV
        </a>
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid gap-3 md:grid-cols-6">
          <div className="relative md:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Search name, company, email, need..."
              className="w-full rounded-lg border border-slate-200 bg-white py-2 pr-3 pl-9 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            />
          </div>
          <select
            aria-label="Filter by source"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">All sources</option>
            <option value="instagram">Instagram (Sim)</option>
            <option value="website">Website</option>
          </select>
          <select
            aria-label="Filter by classification"
            value={classification}
            onChange={(e) => {
              setClassification(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">All classes</option>
            <option value="HOT">HOT</option>
            <option value="WARM">WARM</option>
            <option value="COLD">COLD</option>
          </select>
          <select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">All statuses</option>
            <option value="BOOKING_IN_PROGRESS">Booking In Progress</option>
            <option value="MEETING_BOOKED">Meeting Booked</option>
            <option value="AWAITING_REPLY">Awaiting Reply</option>
            <option value="FOLLOWUP_SENT">Follow-up Sent</option>
            <option value="HUMAN_REVIEW">Human Review</option>
            <option value="HANDED_OVER">Handed Over</option>
            <option value="NURTURE">Nurture</option>
            <option value="PARKED">Parked</option>
            <option value="OPTED_OUT">Opted Out</option>
            <option value="CLOSED">Closed</option>
          </select>
          <select
            aria-label="Minimum confidence"
            value={minConf}
            onChange={(e) => {
              setMinConf(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">Any confidence</option>
            <option value="0.8">≥ 0.80</option>
            <option value="0.65">≥ 0.65</option>
            <option value="0.5">≥ 0.50</option>
          </select>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <div className="flex items-center gap-2">
            <label htmlFor="date-from">From date:</label>
            <input
              id="date-from"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
              className="rounded-md border border-slate-200 px-2 py-1 text-xs"
            />
          </div>
          {hasFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
            >
              <X className="h-3.5 w-3.5" /> Clear filters
            </button>
          )}
        </div>
      </Card>

      {query.isLoading ? (
        <LoadingState label="Loading CRM records..." />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : query.data!.items.length === 0 ? (
        <EmptyState
          title="No matching leads found"
          description="Try clearing filters or submit a new synthetic lead through the Lead Simulator."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
                <tr>
                  <th className="px-4 py-3">
                    <button type="button" onClick={() => toggleSort('name')} className="inline-flex items-center gap-1 hover:text-slate-900">
                      Lead <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3">Company</th>
                  <th className="px-3 py-3">Source</th>
                  <th className="px-3 py-3">Service</th>
                  <th className="px-3 py-3">
                    <button type="button" onClick={() => toggleSort('score')} className="inline-flex items-center gap-1 hover:text-slate-900">
                      Score <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3">Class</th>
                  <th className="px-3 py-3">
                    <button type="button" onClick={() => toggleSort('confidence')} className="inline-flex items-center gap-1 hover:text-slate-900">
                      Confidence <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Owner</th>
                  <th className="px-4 py-3">
                    <button type="button" onClick={() => toggleSort('last_interaction_at')} className="inline-flex items-center gap-1 hover:text-slate-900">
                      Last Activity <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {query.data!.items.map((lead) => (
                  <tr key={lead.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3">
                      <Link to={`/leads/${lead.id}`} className="font-medium text-indigo-700 hover:underline">
                        {lead.name || lead.instagram_username || 'Unnamed Lead'}
                      </Link>
                      <div className="text-xs text-slate-500">{lead.email || lead.phone || 'No direct contact'}</div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-700">{lead.company || '—'}</td>
                    <td className="px-3 py-3">
                      <div className="flex flex-wrap gap-1">
                        {lead.sources.map((s) => (
                          <SourcePill key={s} source={s} />
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-700">{formatService(lead.service_category)}</td>
                    <td className="px-3 py-3 font-semibold tabular-nums text-slate-900">{lead.score}</td>
                    <td className="px-3 py-3">
                      <ClassBadge value={lead.classification} />
                    </td>
                    <td className="px-3 py-3 text-xs tabular-nums text-slate-700">{lead.confidence.toFixed(2)}</td>
                    <td className="px-3 py-3">
                      <StatusBadge value={lead.status} />
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-600">{lead.assigned_owner || 'Unassigned'}</td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap text-slate-500">
                      {formatDateTime(lead.last_interaction_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
            <span>
              Showing {query.data!.items.length} of {query.data!.total} lead(s)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-md border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Previous
              </button>
              <span className="tabular-nums">
                Page {page} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-md border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
