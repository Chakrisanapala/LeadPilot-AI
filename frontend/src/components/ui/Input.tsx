import React from 'react';
import { clsx } from '../../utils/format';

export function Field({
  label,
  htmlFor,
  hint,
  error,
  required,
  children,
}: {
  label: string;
  htmlFor?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={htmlFor} className="block text-[12px] font-medium text-[#17202A]">
        {label}
        {required && <span className="ml-0.5 text-[#B42318]">*</span>}
      </label>
      {children}
      {error ? (
        <p className="text-[12px] text-[#B42318]" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-[12px] text-[#5B6673]">{hint}</p>
      ) : null}
    </div>
  );
}

const CONTROL_BASE =
  'w-full rounded-[6px] border border-[#DDE1E7] bg-white px-3 text-[14px] text-[#17202A] placeholder:text-[#5B6673]/70 transition-colors focus:border-[#1F5FBF] focus:outline-none disabled:bg-[#F0F2F5] disabled:text-[#5B6673]';

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...rest }, ref) => (
    <input ref={ref} className={clsx(CONTROL_BASE, 'h-9', className)} {...rest} />
  )
);
Input.displayName = 'Input';

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, children, ...rest }, ref) => (
    <select ref={ref} className={clsx(CONTROL_BASE, 'h-9 pr-8', className)} {...rest}>
      {children}
    </select>
  )
);
Select.displayName = 'Select';

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...rest }, ref) => (
  <textarea ref={ref} className={clsx(CONTROL_BASE, 'py-2 leading-relaxed', className)} {...rest} />
));
Textarea.displayName = 'Textarea';
