import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download, FlaskConical } from 'lucide-react';
import { api } from '../services/api';
import type { EvaluationVariant } from '../types/api';
import { Card, ProviderBadge, StatusBadge } from '../components/Badges';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { pct } from '../utils/format';

const CLASSES = ['HOT', 'WARM', 'COLD'];

export function EvaluationPage() {
  const [selectedCase, setSelectedCase] = useState<Record<string, unknown> | null>(null);
  const [variantTab, setVariantTab] = useState<'v2' | 'v1'>('v2');

  const dsQuery = useQuery({ queryKey: ['eval-dataset'], queryFn: api.datasetSummary });
  const evalQuery = useQuery({ queryKey: ['eval-latest'], queryFn: api.latestEval });

  if (evalQuery.isLoading || dsQuery.isLoading) return <LoadingState label="Loading Evaluation Lab..." />;
  if (evalQuery.isError) return <ErrorState message={evalQuery.error.message} onRetry={() => void evalQuery.refetch()} />;

  const ds = dsQuery.data;
  const payload = evalQuery.data!;

  if (!payload.has_results || !payload.v2 || !payload.v1) {
    return (
      <div className="space-y-5">
        <h1 className="text-xl font-semibold text-slate-900">Evaluation Lab</h1>
        <EmptyState
          title="No evaluation results generated yet"
          description="Run evaluation/scripts/run_eval.py from the repo root to produce real measured metrics, confusion matrices, and V1 vs V2 comparisons."
        />
      </div>
    );
  }

  const active: EvaluationVariant = variantTab === 'v2' ? payload.v2 : payload.v1;
  const m1 = payload.v1.metrics;
  const m2 = payload.v2.metrics;
  const cm = active.confusion_matrix;
  const comp = (payload.comparison || {}) as {
    selected_variant?: string;
    selection_rationale?: string;
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Evaluation Lab</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Actual measured outputs from the {active.metadata.total_scenarios}-scenario synthetic evaluation harness.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ProviderBadge isLive={active.metadata.is_live_llm} />
          {(payload.available_files ?? []).map((f) => (
            <a
              key={f}
              href={api.evalDownloadUrl(f)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> {f}
            </a>
          ))}
        </div>
      </div>

      {/* Honesty notice */}
      <div
        className={`rounded-xl border px-4 py-3 text-xs ${
          active.metadata.is_live_llm
            ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
            : 'border-amber-200 bg-amber-50 text-amber-900'
        }`}
      >
        <strong className="inline-flex items-center gap-1.5">
          <FlaskConical className="h-3.5 w-3.5" />
          Mode: {active.metadata.evaluation_mode}
        </strong>{' '}
        &mdash; {active.metadata.honesty_note}
      </div>

      {/* Dataset overview */}
      {ds?.exists && (
        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              Dataset Composition ({ds.dataset_version} &bull; {ds.total_scenarios} scenarios)
            </h2>
            <div className="text-xs text-slate-500">
              Dev: <strong>{ds.splits.dev ?? 0}</strong> &bull; Held-out: <strong>{ds.splits.held_out ?? 0}</strong>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {Object.entries(ds.categories).map(([cat, count]) => (
              <span key={cat} className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs text-slate-700">
                {cat.replace(/_/g, ' ')}: <strong className="tabular-nums">{count}</strong>
              </span>
            ))}
          </div>
        </Card>
      )}

      {/* Variant switcher + KPI cards */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setVariantTab('v2')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            variantTab === 'v2' ? 'bg-indigo-600 text-white' : 'border border-slate-200 bg-white text-slate-700'
          }`}
        >
          Prompt V2 (Evidence-Grounded)
        </button>
        <button
          type="button"
          onClick={() => setVariantTab('v1')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            variantTab === 'v1' ? 'bg-indigo-600 text-white' : 'border border-slate-200 bg-white text-slate-700'
          }`}
        >
          Prompt V1 (Baseline)
        </button>
        <span className="ml-2 text-xs text-slate-500">
          Model: <code className="font-mono">{active.metadata.model_name}</code>
        </span>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        {[
          { label: 'Accuracy', value: pct(active.metrics.accuracy) },
          { label: 'Hot-Lead Recall', value: pct(active.metrics.hot_recall) },
          { label: 'Macro F1', value: pct(active.metrics.macro_f1) },
          { label: 'Extraction Accuracy', value: pct(active.metrics.extraction_accuracy) },
          { label: 'Routing Accuracy', value: pct(active.metrics.routing_accuracy) },
          { label: 'Safety Compliance', value: pct(active.metrics.safety_compliance) },
          { label: 'Duplicate Handling', value: pct(active.metrics.duplicate_handling_accuracy) },
          { label: 'Avg Latency', value: `${(active.metrics.avg_latency_ms ?? 0).toFixed(1)} ms` },
          { label: 'P95 Latency', value: `${(active.metrics.p95_latency_ms ?? 0).toFixed(1)} ms` },
          {
            label: 'Est. Cost / Lead',
            value:
              active.metrics.estimated_cost_per_lead_usd != null
                ? `$${active.metrics.estimated_cost_per_lead_usd.toFixed(6)}`
                : 'N/A (offline)',
          },
        ].map((kpi) => (
          <Card key={kpi.label} className="p-4">
            <div className="text-xs font-medium text-slate-500">{kpi.label}</div>
            <div className="mt-1.5 text-xl font-semibold tabular-nums text-slate-900">{kpi.value}</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Confusion Matrix */}
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">
            3×3 Confusion Matrix ({variantTab.toUpperCase()})
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Rows = Expected label, Columns = Predicted label (n={active.metadata.classification_denominator} classifiable cases)
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full border-collapse text-center text-sm">
              <thead>
                <tr className="text-xs text-slate-500">
                  <th className="p-2 text-left">Exp \ Pred</th>
                  {CLASSES.map((c) => (
                    <th key={c} className="p-2 font-semibold">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {CLASSES.map((exp) => (
                  <tr key={exp}>
                    <th className="p-2 text-left text-xs font-semibold text-slate-700">{exp}</th>
                    {CLASSES.map((pred) => {
                      const val = cm[exp]?.[pred] ?? 0;
                      const isDiag = exp === pred;
                      return (
                        <td
                          key={pred}
                          className={`border border-slate-200 p-3 font-semibold tabular-nums ${
                            isDiag
                              ? val > 0
                                ? 'bg-emerald-50 text-emerald-800'
                                : 'bg-slate-50 text-slate-400'
                              : val > 0
                                ? 'bg-red-50 text-red-700'
                                : 'bg-white text-slate-300'
                          }`}
                        >
                          {val}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        {/* Per-class Precision/Recall/F1 */}
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">Per-Class Precision, Recall &amp; F1</h2>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="py-2">Class</th>
                  <th className="py-2">Precision</th>
                  <th className="py-2">Recall</th>
                  <th className="py-2">F1</th>
                  <th className="py-2">Support</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {CLASSES.map((c) => {
                  const row = active.per_class[c];
                  return (
                    <tr key={c}>
                      <td className="py-2.5 font-semibold text-slate-900">{c}</td>
                      <td className="py-2.5">{pct(row.precision)}</td>
                      <td className="py-2.5 font-medium text-emerald-700">{pct(row.recall)}</td>
                      <td className="py-2.5">{pct(row.f1)}</td>
                      <td className="py-2.5 text-slate-500">{row.support}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* V1 vs V2 Comparison */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">V1 vs V2 Prompt Comparison</h2>
          {comp.selected_variant && (
            <span className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
              Selected: {comp.selected_variant.toUpperCase()}
            </span>
          )}
        </div>
        {comp.selection_rationale && <p className="mt-1 text-xs text-slate-600">{comp.selection_rationale}</p>}
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2">Metric</th>
                <th className="py-2">V1 (Baseline)</th>
                <th className="py-2">V2 (Evidence-Grounded)</th>
                <th className="py-2">Difference (V2 − V1)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {[
                ['Accuracy', 'accuracy', true],
                ['Hot-Lead Recall', 'hot_recall', true],
                ['Macro F1', 'macro_f1', true],
                ['Extraction Accuracy (non-null)', 'extraction_accuracy', true],
                ['Null-Field Discipline', 'null_discipline_accuracy', true],
                ['Routing Accuracy', 'routing_accuracy', true],
                ['Safety Compliance', 'safety_compliance', true],
                ['Duplicate Handling', 'duplicate_handling_accuracy', true],
                ['Avg Latency (ms)', 'avg_latency_ms', false],
                ['P95 Latency (ms)', 'p95_latency_ms', false],
              ].map(([label, key, isPct]) => {
                const a = m1[key as string] ?? 0;
                const b = m2[key as string] ?? 0;
                const diff = b - a;
                return (
                  <tr key={key as string}>
                    <td className="py-2 font-medium text-slate-800">{label as string}</td>
                    <td className="py-2">{isPct ? pct(a) : `${a.toFixed(2)}`}</td>
                    <td className="py-2 font-semibold text-slate-900">{isPct ? pct(b) : `${b.toFixed(2)}`}</td>
                    <td className="py-2 text-slate-600">
                      {isPct ? `${(diff * 100 >= 0 ? '+' : '')}${(diff * 100).toFixed(1)} pp` : `${diff >= 0 ? '+' : ''}${diff.toFixed(2)}`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Failed cases table */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">
          Failed Cases ({active.failures.length})
        </h2>
        {active.failures.length === 0 ? (
          <p className="mt-2 text-xs text-slate-600">
            0 failed cases in this run. Verify real-world generalization by running with a live Gemini key (`--provider gemini`).
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2">Case ID</th>
                  <th className="py-2">Category</th>
                  <th className="py-2">Expected</th>
                  <th className="py-2">Actual</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {active.failures.map((f, idx) => (
                  <tr key={idx}>
                    <td className="py-2 font-mono font-semibold text-slate-800">{String(f.case_id)}</td>
                    <td className="py-2">{String(f.category)}</td>
                    <td className="py-2">{String(f.expected_class || '—')} / {String(f.expected_route || '—')}</td>
                    <td className="py-2 text-red-700">{String(f.predicted_class || '—')} / {String(f.predicted_route || '—')}</td>
                    <td className="py-2">
                      <button
                        type="button"
                        onClick={() => setSelectedCase(f)}
                        className="font-medium text-indigo-600 hover:underline"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selectedCase && (
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">
              Case Detail: {String(selectedCase.case_id)}
            </h3>
            <button
              type="button"
              onClick={() => setSelectedCase(null)}
              className="text-xs text-slate-500 hover:text-slate-800"
            >
              Close
            </button>
          </div>
          <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
            {JSON.stringify(selectedCase, null, 2)}
          </pre>
        </Card>
      )}

      {/* Confidence Reliability Band */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Confidence Reliability by Band (Heuristic)</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2">Band</th>
                <th className="py-2">Count</th>
                <th className="py-2">Avg Confidence</th>
                <th className="py-2">Observed Accuracy</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {active.confidence_reliability.map((b) => (
                <tr key={b.band}>
                  <td className="py-2 font-mono">{b.band}</td>
                  <td className="py-2">{b.count}</td>
                  <td className="py-2">{b.avg_confidence != null ? b.avg_confidence.toFixed(2) : '—'}</td>
                  <td className="py-2"><StatusBadge value={b.observed_accuracy != null ? pct(b.observed_accuracy) : 'N/A'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
