import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Link } from 'react-router-dom';
import { CheckCircle2, AlertTriangle, Play, SkipForward, XCircle } from 'lucide-react';
import { api } from '../services/api';
import type { IngestResponse, SamplePreset } from '../types/api';
import { Card, ClassBadge, ProviderBadge, StatusBadge } from '../components/Badges';
import { ScoreBar } from '../components/States';

const websiteSchema = z.object({
  event_id: z.string().optional(),
  name: z.string().min(1, 'Name is required'),
  email: z.string().optional(),
  phone: z.string().optional(),
  company: z.string().optional(),
  location: z.string().optional(),
  service_required: z.string().optional(),
  budget: z.string().optional(),
  timeline: z.string().optional(),
  message: z.string().min(1, 'Message is required'),
  contact_consent: z.boolean(),
});

type WebsiteFormValues = z.infer<typeof websiteSchema>;

const MAX_POINTS: Record<string, number> = {
  service_fit: 25,
  budget: 20,
  timeline: 20,
  authority: 15,
  intent: 15,
  contactability: 5,
};

export function SimulatorPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<'instagram' | 'website' | 'json'>('instagram');
  const [igJson, setIgJson] = useState(
    JSON.stringify(
      {
        event_id: `ig_sim_${Date.now()}`,
        sender_id: 'ig_user_001',
        username: 'sample_business_owner',
        event_type: 'direct_message',
        name: 'Kavya Reddy',
        email: 'kavya.sim@example.com',
        phone: '+91 98480 11223',
        message: 'We need an ecommerce website within three weeks. Our budget is around INR 120000. I am the owner.',
      },
      null,
      2
    )
  );
  const [rawJson, setRawJson] = useState(igJson);
  const [rawChannel, setRawChannel] = useState<'instagram' | 'website'>('instagram');
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const healthQuery = useQuery({ queryKey: ['health'], queryFn: api.health });
  const samplesQuery = useQuery({ queryKey: ['samples'], queryFn: api.samples });

  const form = useForm<WebsiteFormValues>({
    resolver: zodResolver(websiteSchema),
    defaultValues: {
      event_id: '',
      name: 'Priya Nair',
      email: 'priya.nair@example.com',
      phone: '+91 98201 44556',
      company: 'Coastal Logistics',
      location: 'Kochi',
      service_required: 'Website development',
      budget: 'Flexible / not finalized',
      timeline: '2 months',
      message: 'We want to redesign our corporate website to showcase services and capture enquiries.',
      contact_consent: true,
    },
  });

  const runMut = useMutation({
    mutationFn: async (vars: { channel: 'instagram' | 'website'; payload: Record<string, unknown> }) => {
      return vars.channel === 'instagram'
        ? api.ingestInstagram(vars.payload)
        : api.ingestWebsite(vars.payload);
    },
    onSuccess: (data) => {
      setErrorMsg(null);
      setResult(data);
      void qc.invalidateQueries({ queryKey: ['overview'] });
      void qc.invalidateQueries({ queryKey: ['leads'] });
      void qc.invalidateQueries({ queryKey: ['reviews'] });
      void qc.invalidateQueries({ queryKey: ['conversations'] });
    },
    onError: (err: Error) => {
      setErrorMsg(err.message);
    },
  });

  const applyPreset = (preset: SamplePreset) => {
    setErrorMsg(null);
    setResult(null);
    const jsonStr = JSON.stringify(preset.payload, null, 2);
    if (preset.channel === 'instagram') {
      setTab('instagram');
      setIgJson(jsonStr);
      setRawChannel('instagram');
      setRawJson(jsonStr);
    } else {
      setTab('website');
      setRawChannel('website');
      setRawJson(jsonStr);
      const p = preset.payload;
      form.reset({
        event_id: String(p.event_id ?? ''),
        name: String(p.name ?? ''),
        email: String(p.email ?? ''),
        phone: String(p.phone ?? ''),
        company: String(p.company ?? ''),
        location: String(p.location ?? ''),
        service_required: String(p.service_required ?? ''),
        budget: String(p.budget ?? ''),
        timeline: String(p.timeline ?? ''),
        message: String(p.message ?? ''),
        contact_consent: Boolean(p.contact_consent ?? false),
      });
    }
  };

  const submitIg = () => {
    try {
      const parsed = JSON.parse(igJson) as Record<string, unknown>;
      runMut.mutate({ channel: 'instagram', payload: parsed });
    } catch {
      setErrorMsg('Invalid JSON payload in Instagram editor.');
    }
  };

  const submitRaw = () => {
    try {
      const parsed = JSON.parse(rawJson) as Record<string, unknown>;
      runMut.mutate({ channel: rawChannel, payload: parsed });
    } catch {
      setErrorMsg('Invalid JSON syntax.');
    }
  };

  const onWebsiteSubmit = (values: WebsiteFormValues) => {
    const cleanPayload: Record<string, unknown> = { ...values };
    if (!values.event_id?.trim()) delete cleanPayload.event_id;
    runMut.mutate({ channel: 'website', payload: cleanPayload });
  };

  const isLive = healthQuery.data?.llm.is_live_llm ?? false;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Lead Simulator</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Execute the real backend LangGraph workflow using simulated Instagram webhooks or website form submissions.
          </p>
        </div>
        <ProviderBadge isLive={isLive} />
      </div>

      {/* Presets */}
      <Card className="p-4">
        <div className="mb-2 text-xs font-semibold text-slate-600">Load Synthetic Scenario Preset</div>
        <div className="flex flex-wrap gap-2">
          {(samplesQuery.data?.samples ?? []).map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => applyPreset(p)}
              title={p.description}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
            >
              {p.label}
            </button>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Input panel */}
        <Card className="p-5">
          <div className="flex gap-1 rounded-lg bg-slate-100 p-1">
            {(['instagram', 'website', 'json'] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`flex-1 rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                  tab === t ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t === 'instagram' ? 'Instagram (Sim)' : t === 'website' ? 'Website Form' : 'Raw JSON'}
              </button>
            ))}
          </div>

          {tab === 'instagram' && (
            <div className="mt-4 space-y-3">
              <p className="text-xs text-slate-500">
                Simulated Instagram DM / comment / lead-form webhook sent to <code className="font-mono">POST /api/v1/webhooks/instagram</code>.
              </p>
              <textarea
                rows={13}
                value={igJson}
                onChange={(e) => setIgJson(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-xs outline-none focus:border-indigo-500 focus:bg-white"
              />
              <button
                type="button"
                disabled={runMut.isPending}
                onClick={submitIg}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Play className="h-4 w-4" />
                {runMut.isPending ? 'Running Workflow...' : 'Run Instagram Webhook'}
              </button>
            </div>
          )}

          {tab === 'website' && (
            <form onSubmit={form.handleSubmit(onWebsiteSubmit)} className="mt-4 space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="text-xs font-medium text-slate-600">Name *</label>
                  <input {...form.register('name')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                  {form.formState.errors.name && (
                    <p className="mt-0.5 text-xs text-red-600">{form.formState.errors.name.message}</p>
                  )}
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Company</label>
                  <input {...form.register('company')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Email</label>
                  <input {...form.register('email')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Phone</label>
                  <input {...form.register('phone')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Service Required</label>
                  <select {...form.register('service_required')} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm">
                    <option value="">Not specified</option>
                    <option>Website development</option>
                    <option>Mobile application development</option>
                    <option>AI-powered business automation</option>
                    <option>CRM integration</option>
                    <option>Data analytics dashboards</option>
                    <option>E-commerce solutions</option>
                    <option>Chatbot development</option>
                    <option>Custom software development</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Budget</label>
                  <input {...form.register('budget')} placeholder="e.g. INR 120000" className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Timeline</label>
                  <input {...form.register('timeline')} placeholder="e.g. 3 weeks" className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Event ID (optional, for replay test)</label>
                  <input {...form.register('event_id')} placeholder="auto-generated if blank" className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-mono text-xs" />
                </div>
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600">Message *</label>
                <textarea {...form.register('message')} rows={3} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
                {form.formState.errors.message && (
                  <p className="mt-0.5 text-xs text-red-600">{form.formState.errors.message.message}</p>
                )}
              </div>
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input type="checkbox" {...form.register('contact_consent')} className="rounded border-slate-300" />
                Contact consent granted (proactive follow-ups permitted)
              </label>
              <button
                type="submit"
                disabled={runMut.isPending}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Play className="h-4 w-4" />
                {runMut.isPending ? 'Running Workflow...' : 'Submit Website Enquiry'}
              </button>
            </form>
          )}

          {tab === 'json' && (
            <div className="mt-4 space-y-3">
              <div className="flex items-center gap-3 text-xs">
                <label className="font-medium text-slate-600">Target endpoint:</label>
                <select
                  value={rawChannel}
                  onChange={(e) => setRawChannel(e.target.value as 'instagram' | 'website')}
                  className="rounded-md border border-slate-200 px-2 py-1"
                >
                  <option value="instagram">Instagram Webhook</option>
                  <option value="website">Website Lead Form</option>
                </select>
              </div>
              <textarea
                rows={13}
                value={rawJson}
                onChange={(e) => setRawJson(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-xs outline-none focus:border-indigo-500 focus:bg-white"
              />
              <button
                type="button"
                disabled={runMut.isPending}
                onClick={submitRaw}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Play className="h-4 w-4" /> Execute Payload
              </button>
            </div>
          )}

          {errorMsg && (
            <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {errorMsg}
            </div>
          )}
        </Card>

        {/* Output panel */}
        <div className="space-y-4">
          {!result ? (
            <Card className="flex h-full min-h-[380px] flex-col items-center justify-center p-8 text-center">
              <Play className="mb-3 h-8 w-8 text-slate-300" />
              <h2 className="text-sm font-semibold text-slate-700">Ready to Execute Workflow</h2>
              <p className="mt-1 max-w-sm text-xs text-slate-500">
                Select any preset or edit a payload and click run. Every execution step shown here comes from real backend LangGraph traces.
              </p>
            </Card>
          ) : (
            <>
              <Card className="p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ClassBadge value={result.classification} />
                    <StatusBadge value={result.route} />
                    <StatusBadge value={result.status} />
                  </div>
                  <ProviderBadge isLive={result.is_live_llm} />
                </div>

                <div className="mt-4 grid grid-cols-3 gap-3 rounded-lg bg-slate-50 p-3 text-center">
                  <div>
                    <div className="text-[11px] text-slate-500">Score</div>
                    <div className="text-xl font-semibold tabular-nums text-slate-900">
                      {result.score ?? '—'}{result.score != null ? '/100' : ''}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-500">Confidence</div>
                    <div className="text-xl font-semibold tabular-nums text-slate-900">
                      {result.confidence != null ? result.confidence.toFixed(2) : '—'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-500">Duration</div>
                    <div className="text-xl font-semibold tabular-nums text-slate-900">
                      {result.duration_ms.toFixed(0)} ms
                    </div>
                  </div>
                </div>

                <p className="mt-3 text-xs text-slate-700">{result.reason}</p>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
                  <span>Trace: <code className="font-mono text-slate-700">{result.trace_id.slice(0, 12)}</code></span>
                  <span>Dedup: <strong className="text-slate-700">{result.dedup_action}</strong></span>
                  <span>Prompt: <code className="font-mono">{result.prompt_version}</code></span>
                  {result.lead_id && (
                    <Link to={`/leads/${result.lead_id}`} className="font-medium text-indigo-600 hover:underline">
                      Open CRM Record →
                    </Link>
                  )}
                </div>

                {result.safety_flags.length > 0 && (
                  <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-1.5 text-xs text-red-800">
                    <strong>Safety Flags:</strong> {result.safety_flags.join(', ')}
                  </div>
                )}

                {Object.keys(result.signals).length > 0 && (
                  <div className="mt-4 grid gap-2 sm:grid-cols-2">
                    {Object.entries(MAX_POINTS).map(([k, max]) => (
                      <ScoreBar
                        key={k}
                        label={k.replace(/_/g, ' ')}
                        value={result.signals[k] ?? 0}
                        max={max}
                      />
                    ))}
                  </div>
                )}
              </Card>

              {result.generated_message && (
                <Card className="p-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold text-slate-800">Generated Approved Template Message</h3>
                    <StatusBadge value={result.delivery_status} />
                  </div>
                  <p className="mt-2 whitespace-pre-wrap rounded-lg bg-indigo-50/60 p-3 text-xs text-slate-800">
                    {result.generated_message}
                  </p>
                </Card>
              )}

              <Card className="p-4">
                <h3 className="text-xs font-semibold text-slate-800">Actual Backend Execution Timeline</h3>
                <ol className="mt-3 space-y-2">
                  {result.steps.map((step, idx) => {
                    const Icon =
                      step.status === 'OK'
                        ? CheckCircle2
                        : step.status === 'WARN'
                          ? AlertTriangle
                          : step.status === 'SKIPPED'
                            ? SkipForward
                            : XCircle;
                    const color =
                      step.status === 'OK'
                        ? 'text-emerald-600'
                        : step.status === 'WARN'
                          ? 'text-amber-600'
                          : step.status === 'SKIPPED'
                            ? 'text-slate-400'
                            : 'text-red-600';
                    return (
                      <li key={idx} className="flex items-start gap-2.5 text-xs">
                        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${color}`} />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-medium text-slate-800">{step.node}</span>
                            <span className="tabular-nums text-[11px] text-slate-400">{step.duration_ms.toFixed(1)} ms</span>
                          </div>
                          <p className="text-slate-600">{step.summary}</p>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
