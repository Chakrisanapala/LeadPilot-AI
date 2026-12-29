import React from 'react';
import { AlertCircle, Inbox } from 'lucide-react';
import { Button } from './Button';

export function SkeletonLoader({ rows = 5, label = 'Loading' }: { rows?: number; label?: string }) {
  return (
    <div
      className="space-y-3 rounded-[6px] border border-[#DDE1E7] bg-white p-5"
      role="status"
      aria-label={label}
    >
      <div className="h-5 w-40 rounded-[4px] bg-[#E8ECEF]" />
      <div className="space-y-2.5">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="grid grid-cols-12 gap-3">
            <div className="col-span-4 h-4 rounded-[4px] bg-[#F0F2F5]" />
            <div className="col-span-3 h-4 rounded-[4px] bg-[#F0F2F5]" />
            <div className="col-span-3 h-4 rounded-[4px] bg-[#F0F2F5]" />
            <div className="col-span-2 h-4 rounded-[4px] bg-[#F0F2F5]" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function ErrorState({
  title = 'Could not load this page',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-[6px] border border-[#FECDCA] bg-[#FEF3F2] px-6 py-10 text-center"
    >
      <AlertCircle className="mb-2 h-5 w-5 text-[#B42318]" aria-hidden="true" />
      <p className="text-[14px] font-semibold text-[#B42318]">{title}</p>
      <p className="mt-1 max-w-md text-[14px] text-[#5B6673]">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry} className="mt-4">
          Try again
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-[6px] border border-dashed border-[#DDE1E7] bg-white px-6 py-12 text-center">
      <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-[6px] bg-[#F0F2F5] text-[#5B6673]">
        <Inbox className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="text-[14px] font-semibold text-[#17202A]">{title}</h3>
      <p className="mt-1 max-w-md text-[14px] text-[#5B6673]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ScoreBar({
  label,
  value,
  max,
}: {
  label: string;
  value: number;
  max: number;
}) {
  const widthPct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[12px]">
        <span className="font-medium text-[#101828]">{label}</span>
        <span className="tabular-nums text-[#475467]">
          {value} / {max}
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-[4px] bg-[#F2F4F7]">
        <div className="h-full rounded-[4px] bg-[#175CD3]" style={{ width: `${widthPct}%` }} />
      </div>
    </div>
  );
}
