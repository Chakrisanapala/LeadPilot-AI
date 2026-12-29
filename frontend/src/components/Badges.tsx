import React from 'react';
import { clsx } from '../utils/format';

export function ClassBadge({ value }: { value: string | null | undefined }) {
  if (!value) {
    return (
      <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
        Unscored
      </span>
    );
  }
  const upper = value.toUpperCase();
  const styles =
    upper === 'HOT'
      ? 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200'
      : upper === 'WARM'
        ? 'bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200'
        : 'bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-200';
  return (
    <span className={clsx('inline-flex items-center rounded-md px-2 py-0.5 text-xs font-semibold', styles)}>
      {upper}
    </span>
  );
}

export function StatusBadge({ value }: { value: string | null | undefined }) {
  const s = (value || 'NEW').toUpperCase();
  let tone = 'bg-slate-100 text-slate-700 ring-slate-200';
  if (['MEETING_BOOKED', 'RESOLVED', 'RECOVERED', 'CONFIRMED', 'VALID', 'OK', 'SENT', 'DISPATCHED'].includes(s)) {
    tone = 'bg-emerald-50 text-emerald-700 ring-emerald-200';
  } else if (['BOOKING_IN_PROGRESS', 'SCORED', 'QUALIFYING', 'ACCEPTED', 'SIMULATED', 'SCHEDULED'].includes(s)) {
    tone = 'bg-indigo-50 text-indigo-700 ring-indigo-200';
  } else if (['AWAITING_REPLY', 'FOLLOWUP_SCHEDULED', 'FOLLOWUP_SENT', 'NURTURE', 'PENDING', 'WARN', 'REPAIRED', 'MEDIUM'].includes(s)) {
    tone = 'bg-amber-50 text-amber-700 ring-amber-200';
  } else if (['HUMAN_REVIEW', 'FAILED', 'ERROR', 'OPTED_OUT', 'UNRESOLVED', 'SUPPRESSED', 'HIGH', 'CANCELLED', 'BLOCKED'].includes(s)) {
    tone = 'bg-red-50 text-red-700 ring-red-200';
  }
  return (
    <span className={clsx('inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset', tone)}>
      {s.replace(/_/g, ' ')}
    </span>
  );
}

export function SourcePill({ source }: { source: string }) {
  const isIg = source.toLowerCase() === 'instagram';
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset',
        isIg
          ? 'bg-violet-50 text-violet-700 ring-violet-200'
          : 'bg-sky-50 text-sky-700 ring-sky-200'
      )}
    >
      {isIg ? 'Instagram (Sim)' : 'Website'}
    </span>
  );
}

export function ProviderBadge({ isLive }: { isLive: boolean }) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset',
        isLive
          ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
          : 'bg-amber-50 text-amber-800 ring-amber-200'
      )}
    >
      <span
        className={clsx(
          'h-1.5 w-1.5 rounded-full',
          isLive ? 'bg-emerald-500' : 'bg-amber-500'
        )}
      />
      {isLive ? 'LIVE LLM' : 'OFFLINE SIMULATION'}
    </span>
  );
}

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={clsx('rounded-xl border border-slate-200 bg-white shadow-xs', className)}>
      {children}
    </div>
  );
}
