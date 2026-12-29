import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Clock, Save } from 'lucide-react';
import { api } from '../services/api';
import { Card, ProviderBadge, StatusBadge } from '../components/Badges';
import { ErrorState, LoadingState } from '../components/States';

export function SettingsPage() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });

  const [hotThreshold, setHotThreshold] = useState(75);
  const [warmThreshold, setWarmThreshold] = useState(45);
  const [confThreshold, setConfThreshold] = useState(0.65);
  const [maxProactive, setMaxProactive] = useState(3);
  const [minInterval, setMinInterval] = useState(24);
  const [timeoutHours, setTimeoutHours] = useState(24);
  const [promptVersion, setPromptVersion] = useState<'v1' | 'v2'>('v2');
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const p = query.data?.policy;
    if (!p) return;
    setHotThreshold(Number(p.score_hot_threshold ?? 75));
    setWarmThreshold(Number(p.score_warm_threshold ?? 45));
    setConfThreshold(Number(p.confidence_low_threshold ?? 0.65));
    setMaxProactive(Number(p.max_proactive_followups_per_7_days ?? 3));
    setMinInterval(Number(p.min_followup_interval_hours ?? 24));
    setTimeoutHours(Number(p.clarification_timeout_hours ?? 24));
    setPromptVersion((p.active_prompt_version === 'v1' ? 'v1' : 'v2'));
  }, [query.data]);

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateSettings({
        score_hot_threshold: hotThreshold,
        score_warm_threshold: warmThreshold,
        confidence_low_threshold: confThreshold,
        max_proactive_followups_per_7_days: maxProactive,
        min_followup_interval_hours: minInterval,
        clarification_timeout_hours: timeoutHours,
        active_prompt_version: promptVersion,
      }),
    onSuccess: () => {
      setNotice('Runtime policy saved to database.');
      void qc.invalidateQueries({ queryKey: ['settings'] });
      void qc.invalidateQueries({ queryKey: ['health'] });
    },
    onError: (err: Error) => setNotice(`Error: ${err.message}`),
  });

  const clockMut = useMutation({
    mutationFn: () => api.advanceClock(25),
    onSuccess: (res) => {
      setNotice(`Test clock advanced +25h: processed ${res.processed_count} due follow-up job(s).`);
      void qc.invalidateQueries({ queryKey: ['overview'] });
      void qc.invalidateQueries({ queryKey: ['leads'] });
    },
  });

  if (query.isLoading) return <LoadingState label="Loading settings..." />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  const provider = query.data!.provider;
  const infra = query.data!.infrastructure;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Settings &amp; Provider Health</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Secrets remain strictly server-side in <code className="font-mono">backend/.env</code> and are never returned to the browser.
        </p>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">LLM Provider Status</h2>
            <ProviderBadge isLive={Boolean(provider.is_live_llm)} />
          </div>
          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex justify-between"><dt className="text-slate-500">Configured Provider</dt><dd className="font-mono font-medium">{String(provider.configured_provider)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Effective Runtime Provider</dt><dd className="font-mono font-medium">{String(provider.effective_provider)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Model Identifier</dt><dd className="font-mono font-medium">{String(provider.model_name)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Gemini API Key Set</dt><dd><StatusBadge value={provider.gemini_api_key_configured ? 'OK' : 'WARN'} /></dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Admin API Key Set</dt><dd><StatusBadge value={provider.admin_api_key_configured ? 'OK' : 'WARN'} /></dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Disk Cache Enabled</dt><dd className="font-medium">{provider.cache_enabled ? 'Yes' : 'No'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Free-Tier Pacing</dt><dd className="font-medium tabular-nums">{String(provider.min_interval_seconds)}s min interval</dd></div>
          </dl>
          {Boolean(provider.fallback_reason) && (
            <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              {String(provider.fallback_reason)}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">Infrastructure &amp; Adapters</h2>
          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex justify-between"><dt className="text-slate-500">Database</dt><dd className="font-medium">{String(infra.database_dialect)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">DB Connection</dt><dd><StatusBadge value={infra.database_connected ? 'OK' : 'ERROR'} /></dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Delivery Adapter</dt><dd className="capitalize font-medium">{String(infra.delivery_adapter)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Calendar Adapter</dt><dd className="capitalize font-medium">{String(infra.calendar_adapter)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Default Timezone</dt><dd className="font-mono">{String(infra.default_timezone)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Demo Mode</dt><dd className="font-medium">{infra.demo_mode ? 'Enabled' : 'Disabled'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Langfuse Tracing</dt><dd className="font-medium">{infra.langfuse_enabled ? 'Enabled' : 'Local traces only'}</dd></div>
          </dl>

          <div className="mt-5 border-t border-slate-100 pt-4">
            <div className="text-xs font-semibold text-slate-700">Deterministic Scheduler Test Clock</div>
            <p className="mt-1 text-xs text-slate-500">
              Simulate +25 hours passing to test clarification timeouts and scheduled warm reminders without waiting.
            </p>
            <button
              type="button"
              disabled={clockMut.isPending}
              onClick={() => clockMut.mutate()}
              className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Clock className="h-3.5 w-3.5" />
              {clockMut.isPending ? 'Processing...' : 'Advance Clock +25 Hours'}
            </button>
          </div>
        </Card>
      </div>

      {/* Editable persisted policy */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Scoring, Confidence &amp; Follow-up Policy (Persisted)</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="text-xs font-medium text-slate-600">HOT Threshold (score)</label>
            <input type="number" value={hotThreshold} onChange={(e) => setHotThreshold(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">WARM Threshold (score)</label>
            <input type="number" value={warmThreshold} onChange={(e) => setWarmThreshold(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Low Confidence Threshold</label>
            <input type="number" step="0.05" min="0.2" max="0.95" value={confThreshold} onChange={(e) => setConfThreshold(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Active Prompt Version</label>
            <select value={promptVersion} onChange={(e) => setPromptVersion(e.target.value as 'v1' | 'v2')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm">
              <option value="v2">v2 (Evidence-Grounded)</option>
              <option value="v1">v1 (Baseline)</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Max Proactive / 7 Days</label>
            <input type="number" value={maxProactive} onChange={(e) => setMaxProactive(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Min Interval (hours)</label>
            <input type="number" value={minInterval} onChange={(e) => setMinInterval(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Clarification Timeout (h)</label>
            <input type="number" value={timeoutHours} onChange={(e) => setTimeoutHours(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm tabular-nums" />
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={saveMut.isPending}
            onClick={() => saveMut.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            <Save className="h-4 w-4" />
            {saveMut.isPending ? 'Saving...' : 'Save Policy'}
          </button>
          {notice && <span className="text-xs text-slate-700">{notice}</span>}
        </div>
      </Card>
    </div>
  );
}
