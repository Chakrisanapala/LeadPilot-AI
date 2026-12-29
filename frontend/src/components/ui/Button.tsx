import React from 'react';
import { Loader2 } from 'lucide-react';
import { clsx } from '../../utils/format';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: 'bg-[#175CD3] text-white border border-[#175CD3] hover:bg-[#1849A9] disabled:opacity-55',
  secondary: 'bg-white text-[#101828] border border-[#E4E7EC] hover:bg-[#F9FAFB] disabled:opacity-55',
  ghost: 'bg-transparent text-[#475467] border border-transparent hover:bg-[#F2F4F7] hover:text-[#101828] disabled:opacity-55',
  danger: 'bg-[#B42318] text-white border border-[#B42318] hover:bg-[#912018] disabled:opacity-55',
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-[12px] gap-1.5',
  md: 'h-9 px-3.5 text-[14px] gap-2',
};

export function Button({
  variant = 'secondary',
  size = 'md',
  loading = false,
  disabled,
  className,
  children,
  type = 'button',
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex items-center justify-center rounded-[6px] font-medium transition-colors cursor-pointer disabled:cursor-not-allowed whitespace-nowrap',
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...rest}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
      {children}
    </button>
  );
}
