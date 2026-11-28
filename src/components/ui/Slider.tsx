"use client";

import { useId, type ChangeEventHandler, type CSSProperties, type ReactNode } from "react";

/** Optional non-linear position <-> value mapping (see lib/budget.ts). */
export type SliderScale = {
  maxPos: number;
  toPos: (value: number) => number;
  fromPos: (pos: number) => number;
};

export default function Slider({
  id,
  label,
  value,
  displayValue,
  valueText,
  min,
  max,
  step = 1,
  scale,
  minLabel,
  maxLabel,
  onChange,
  onValueChange,
}: {
  id?: string;
  label: ReactNode;
  value: number;
  displayValue: ReactNode;
  /** read by screen readers instead of the raw position (aria-valuetext) */
  valueText?: string;
  min: number;
  max: number;
  step?: number;
  /** opt-in: the track position is mapped through this scale (home budget) */
  scale?: SliderScale;
  minLabel?: ReactNode;
  maxLabel?: ReactNode;
  /** linear mode only: the raw input event (value = e.target.value) */
  onChange?: ChangeEventHandler<HTMLInputElement>;
  /** both modes: the new VALUE (already mapped back when `scale` is set) */
  onValueChange?: (value: number) => void;
}) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const pos = scale ? scale.toPos(value) : value;
  const lo = scale ? 0 : min;
  const hi = scale ? scale.maxPos : max;
  // share of the track that is "filled" (globals.css paints it from --fill)
  const fill = hi > lo ? Math.min(100, Math.max(0, ((pos - lo) / (hi - lo)) * 100)) : 0;
  return (
    <div className="w-full">
      <div className="flex items-center justify-between gap-3 mb-1">
        <label htmlFor={inputId} className="text-sm text-ink">
          {label}
        </label>
        <output htmlFor={inputId} className="text-base font-bold text-ink" aria-hidden="true">
          {displayValue}
        </output>
      </div>
      <input
        id={inputId}
        type="range"
        className="w-full"
        style={{ "--fill": `${fill}%` } as CSSProperties}
        min={scale ? 0 : min}
        max={scale ? scale.maxPos : max}
        step={scale ? 1 : step}
        value={pos}
        aria-valuetext={valueText ?? (typeof displayValue === "string" ? displayValue : undefined)}
        onChange={(e) => {
          if (!scale) onChange?.(e);
          const raw = Number(e.target.value);
          onValueChange?.(scale ? scale.fromPos(raw) : raw);
        }}
      />
      {(minLabel || maxLabel) && (
        // RTL: the track starts on the right, so the minimum label comes first
        <div className="flex justify-between text-[13px] text-muted mt-0.5" aria-hidden="true">
          <span>{minLabel}</span>
          <span>{maxLabel}</span>
        </div>
      )}
    </div>
  );
}
