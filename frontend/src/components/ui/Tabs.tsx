import { clsx } from '../../utils/format';

export interface TabOption<K extends string> {
  id: K;
  label: string;
  count?: number;
}

export function Tabs<K extends string>({
  tabs,
  active,
  onChange,
  ariaLabel = 'Section tabs',
}: {
  tabs: TabOption<K>[];
  active: K;
  onChange: (id: K) => void;
  ariaLabel?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className="flex flex-wrap gap-1 border-b border-[#DDE1E7]"
    >
      {tabs.map((tab) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(tab.id)}
            className={clsx(
              '-mb-px inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-[14px] font-medium transition-colors cursor-pointer whitespace-nowrap',
              selected
                ? 'border-[#175CD3] text-[#1849A9]'
                : 'border-transparent text-[#475467] hover:border-[#E4E7EC] hover:text-[#101828]'
            )}
          >
            <span>{tab.label}</span>
            {typeof tab.count === 'number' && (
              <span
                className={clsx(
                  'rounded-[4px] px-1.5 py-0.5 text-[12px] font-medium tabular-nums leading-none',
                  selected ? 'bg-[#EFF4FF] text-[#1849A9]' : 'bg-[#F2F4F7] text-[#475467]'
                )}
              >
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
