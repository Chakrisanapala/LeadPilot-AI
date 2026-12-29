import React from 'react';
import { clsx } from '../../utils/format';

export type BadgeTone = 'hot' | 'warm' | 'cold' | 'success' | 'accent' | 'neutral';

const TONE_CLASSES: Record<BadgeTone, string> = {
  hot: 'bg-[#FEF3F2] text-[#B42318] border-[#FECDCA]',
  warm: 'bg-[#FFFAEB] text-[#B54708] border-[#FEDF89]',
  cold: 'bg-[#F2F4F7] text-[#475569] border-[#E4E7EC]',
  success: 'bg-[#ECFDF3] text-[#067647] border-[#ABEFC6]',
  accent: 'bg-[#EFF4FF] text-[#1849A9] border-[#D1E0FF]',
  neutral: 'bg-white text-[#475467] border-[#E4E7EC]',
};

const DOT_CLASSES: Record<BadgeTone, string> = {
  hot: 'bg-[#B42318]',
  warm: 'bg-[#B54708]',
  cold: 'bg-[#475467]',
  success: 'bg-[#067647]',
  accent: 'bg-[#175CD3]',
  neutral: 'bg-[#475467]',
};

export function StatusBadge({
  tone = 'neutral',
  label,
  dot = false,
  className,
}: {
  tone?: BadgeTone;
  label: string;
  dot?: boolean;
  className?: string;
}) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-[4px] border px-2 py-0.5 text-[12px] font-medium leading-4 whitespace-nowrap',
        TONE_CLASSES[tone],
        className
      )}
    >
      {dot && <span className={clsx('h-1.5 w-1.5 rounded-full shrink-0', DOT_CLASSES[tone])} aria-hidden="true" />}
      {label}
    </span>
  );
}

export function Panel({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={clsx('rounded-[6px] border border-[#E4E7EC] bg-white', className)}>
      {children}
    </div>
  );
}

export function priorityTone(classification: string | null | undefined): BadgeTone {
  const c = (classification || '').toUpperCase();
  if (c === 'HOT') return 'hot';
  if (c === 'WARM') return 'warm';
  if (c === 'COLD') return 'cold';
  return 'neutral';
}

export function leadStatusTone(status: string | null | undefined): BadgeTone {
  const s = (status || '').toUpperCase();
  if (['MEETING_BOOKED', 'RESOLVED', 'RECOVERED', 'CONFIRMED', 'SENT', 'DISPATCHED', 'OK', 'VALID'].includes(s)) {
    return 'success';
  }
  if (['HUMAN_REVIEW', 'FAILED', 'ERROR', 'OPTED_OUT', 'UNRESOLVED', 'SUPPRESSED', 'BLOCKED', 'HIGH'].includes(s)) {
    return 'hot';
  }
  if (['BOOKING_IN_PROGRESS', 'SCORED', 'QUALIFYING', 'ACCEPTED', 'HANDED_OVER'].includes(s)) {
    return 'accent';
  }
  if (['AWAITING_REPLY', 'FOLLOWUP_SCHEDULED', 'FOLLOWUP_SENT', 'NURTURE', 'PENDING', 'SCHEDULED', 'SIMULATED', 'MEDIUM', 'REPAIRED', 'WARN'].includes(s)) {
    return 'warm';
  }
  return 'cold';
}
