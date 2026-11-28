import type { ChangeEventHandler, ReactNode } from "react";

export default function Select({
  value,
  onChange,
  disabled = false,
  ariaLabel,
  children,
}: {
  value: string;
  onChange?: ChangeEventHandler<HTMLSelectElement>;
  disabled?: boolean;
  ariaLabel?: string;
  children: ReactNode;
}) {
  return (
    <select
      className="h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink"
      value={value}
      onChange={onChange}
      disabled={disabled}
      aria-label={ariaLabel}
    >
      {children}
    </select>
  );
}
