export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatBudget(min?: number | null, max?: number | null, currency?: string | null): string {
  if (min == null && max == null) return 'Not stated';
  const cur = currency || 'INR';
  const fmt = (n: number) =>
    new Intl.NumberFormat(cur === 'INR' ? 'en-IN' : 'en-US', {
      maximumFractionDigits: 0,
    }).format(n);
  if (min != null && max != null && min !== max) {
    return `${cur} ${fmt(min)}–${fmt(max)}`;
  }
  return `${cur} ${fmt(max ?? min ?? 0)}`;
}

export function formatService(svc?: string | null): string {
  if (!svc) return 'Unspecified';
  return svc
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function pct(val?: number | null, digits = 1): string {
  if (val == null || Number.isNaN(val)) return 'N/A';
  return `${(val * 100).toFixed(digits)}%`;
}

export function clsx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}
