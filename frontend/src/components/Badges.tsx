import React from 'react';
import { StatusBadge as BaseBadge, Panel, leadStatusTone, priorityTone } from './ui/StatusBadge';
import { formatLeadStatus, formatPriorityLabel, formatSourceLabel } from '../utils/plainLanguage';

/** Compatibility adapters for pages not yet migrated in Step 1. */

export function ClassBadge({ value }: { value: string | null | undefined }) {
  return <BaseBadge tone={priorityTone(value)} label={formatPriorityLabel(value)} />;
}

export function StatusBadge({ value }: { value: string | null | undefined }) {
  return <BaseBadge tone={leadStatusTone(value)} label={formatLeadStatus(value)} />;
}

export function SourcePill({ source }: { source: string }) {
  return <BaseBadge tone="neutral" label={formatSourceLabel(source)} />;
}

export function ProviderBadge({ isLive }: { isLive: boolean }) {
  return (
    <BaseBadge
      dot
      tone={isLive ? 'success' : 'warm'}
      label={isLive ? 'Live AI' : 'Offline simulation'}
    />
  );
}

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <Panel className={className}>{children}</Panel>;
}
