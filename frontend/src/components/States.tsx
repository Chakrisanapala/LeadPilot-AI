import { EmptyState, ErrorState, ScoreBar, SkeletonLoader } from './ui/States';

export function LoadingState({ label = 'Loading data...' }: { label?: string }) {
  return <SkeletonLoader rows={5} label={label} />;
}

export { ErrorState, EmptyState, ScoreBar };
