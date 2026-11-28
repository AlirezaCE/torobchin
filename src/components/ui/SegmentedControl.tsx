import type { ReactNode } from "react";

export type SegmentOption<T extends string | number> = { value: T; label: ReactNode; title?: string };

/** Equal-width pill group in one row (e.g. RAM 16 / 32 / 64). Each option is
 *  a toggle button (aria-pressed), like Chip, so screen readers hear the
 *  current choice; the visible group name comes from `labelledBy`. */
export default function SegmentedControl<T extends string | number>({
  options,
  value,
  onChange,
  labelledBy,
  disabled = false,
}: {
  options: SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
  labelledBy?: string;
  disabled?: boolean;
}) {
  return (
    <div
      role="group"
      aria-labelledby={labelledBy}
      className="grid grid-flow-col auto-cols-fr gap-0.5 p-0.5 rounded-lg bg-subtle border border-line"
    >
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={on}
            title={o.title}
            disabled={disabled}
            onClick={() => {
              if (!on) onChange(o.value);
            }}
            className={`min-w-0 min-h-8 pointer-coarse:min-h-11 px-1 py-1 rounded-md text-[12px] font-bold leading-4 transition-colors ${
              on ? "bg-brand text-white" : "text-ink hover:bg-surface"
            } disabled:cursor-wait`}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
