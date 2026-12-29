import { useEffect, useRef } from 'react';
import { Button } from './Button';

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  loading = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'primary' | 'danger';
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      aria-describedby="confirm-dialog-desc"
    >
      <div className="fixed inset-0 bg-[#17202A]/35" onClick={onCancel} aria-hidden="true" />
      <div className="relative z-10 w-full max-w-md rounded-[6px] border border-[#DDE1E7] bg-white p-5 shadow-lg">
        <h2 id="confirm-dialog-title" className="text-[18px] font-semibold text-[#17202A]">
          {title}
        </h2>
        <p id="confirm-dialog-desc" className="mt-2 text-[14px] text-[#5B6673]">
          {description}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <button
            ref={cancelRef}
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="h-9 rounded-[6px] border border-[#DDE1E7] bg-white px-3.5 text-[14px] font-medium text-[#17202A] hover:bg-[#F0F2F5] cursor-pointer disabled:opacity-55"
          >
            {cancelLabel}
          </button>
          <Button variant={variant} loading={loading} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
