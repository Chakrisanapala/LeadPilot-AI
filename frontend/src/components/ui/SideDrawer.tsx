import React, { useEffect, useRef } from 'react';
import { X } from 'lucide-react';

export function SideDrawer({
  open,
  onClose,
  title,
  subtitle,
  headerBadges,
  footer,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  headerBadges?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    closeBtnRef.current?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = prevOverflow;
      previousFocusRef.current?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <div
        className="fixed inset-0 bg-[#17202A]/30"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="relative z-10 flex h-full w-full max-w-[520px] flex-col border-l border-[#DDE1E7] bg-white shadow-lg">
        <div className="flex items-start justify-between gap-3 border-b border-[#DDE1E7] px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-[18px] font-semibold text-[#17202A]">{title}</h2>
              {headerBadges}
            </div>
            {subtitle && <p className="mt-0.5 text-[12px] text-[#5B6673]">{subtitle}</p>}
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close panel"
            className="rounded-[6px] p-1.5 text-[#5B6673] hover:bg-[#F0F2F5] hover:text-[#17202A] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && (
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#DDE1E7] bg-[#F6F7F9] px-5 py-3">
            {footer}
          </div>
        )}
      </aside>
    </div>
  );
}
