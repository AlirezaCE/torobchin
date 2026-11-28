"use client";

import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
  Scatter,
  CartesianGrid,
} from "recharts";
import { faBuild } from "@/lib/fa/build";
import { faCommon } from "@/lib/fa/common";
import { toFaDigits } from "@/lib/format";

// Colors come from the design tokens in globals.css (never write hex colors here).
// Each mark also has its own SHAPE, so the legend does not rely on colour.
type MarkShape = "circle" | "square" | "triangle" | "diamond";
const MARK_STYLE: Record<string, { color: string; shape: MarkShape }> = {
  value: { color: "var(--color-ok)", shape: "circle" },
  best: { color: "var(--color-action)", shape: "square" },
  stretch: { color: "var(--color-warn)", shape: "triangle" },
  target: { color: "var(--color-ai)", shape: "diamond" },
};
const FALLBACK_STYLE = { color: "var(--color-ai)", shape: "circle" as MarkShape };
const TICK = { fontSize: 12, fill: "var(--color-muted)" };
const TOOLTIP_STYLE = {
  direction: "rtl" as const,
  fontSize: 12,
  borderRadius: 8,
  border: "1px solid var(--color-line)",
  backgroundColor: "var(--color-surface)",
  color: "var(--color-ink)",
};
// Ticks are plain numbers; the unit is written once under the axis in HTML
// (mixed Persian number + unit inside the LTR SVG renders in the wrong order).

/** Legend swatch drawn with the same shape as the mark on the chart. */
function Swatch({ shape, color }: { shape: MarkShape; color: string }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="shrink-0">
      {shape === "circle" && <circle cx="6" cy="6" r="5" fill={color} />}
      {shape === "square" && <rect x="1.5" y="1.5" width="9" height="9" fill={color} />}
      {shape === "triangle" && <path d="M6 1 L11 11 L1 11 Z" fill={color} />}
      {shape === "diamond" && <path d="M6 0.5 L11.5 6 L6 11.5 L0.5 6 Z" fill={color} />}
    </svg>
  );
}

export default function BudgetChart({
  points,
  marks,
  budgetToman,
  titles = faBuild.cardTitles,
  unit = "FPS",
}: {
  points: { totalToman: number; score: number }[];
  marks: { cardId: string; totalToman: number; score: number }[];
  budgetToman: number;
  titles?: Record<string, string>; // card names (daily mode: «بیشترین عملکرد»)
  unit?: string; // tooltip unit: FPS or «امتیاز»
}) {
  const data = points.map((p) => ({ x: p.totalToman / 1_000_000, y: p.score }));
  const budgetM = budgetToman / 1_000_000;
  const markGroups = Array.from(new Set(marks.map((m) => m.cardId)));
  const xs = data.map((d) => d.x);
  const summary =
    xs.length > 0
      ? faBuild.chartAria(
          unit,
          toFaDigits(Math.round(Math.min(...xs))),
          toFaDigits(Math.round(Math.max(...xs))),
          toFaDigits(Math.round(budgetM)),
        )
      : faBuild.chartAria(unit, "—", "—", toFaDigits(Math.round(budgetM)));

  return (
    <figure className="m-0">
      <div className="h-60 md:h-72 w-full" dir="ltr" role="img" aria-label={summary}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid stroke="var(--color-divider)" />
            <XAxis
              type="number"
              dataKey="x"
              domain={["auto", "auto"]}
              tickFormatter={(v: number) => toFaDigits(Math.round(v))}
              tick={TICK}
            />
            <YAxis tickFormatter={(v: number) => toFaDigits(v)} tick={TICK} width={40} />
            <Tooltip
              formatter={(value) => [`${toFaDigits(Math.round(Number(value ?? 0)))}`, unit]}
              labelFormatter={(l) => `${toFaDigits(Math.round(Number(l ?? 0)))} ${faCommon.million}`}
              contentStyle={TOOLTIP_STYLE}
            />
            <ReferenceLine x={budgetM} stroke="var(--color-brand)" strokeDasharray="6 4" />
            <Line type="monotone" dataKey="y" stroke="var(--color-info)" strokeWidth={2} dot={false} isAnimationActive={false} />
            {markGroups.map((cardId) => {
              const st = MARK_STYLE[cardId] ?? FALLBACK_STYLE;
              return (
                <Scatter
                  key={cardId}
                  name={titles[cardId] ?? cardId}
                  data={marks
                    .filter((m) => m.cardId === cardId)
                    .map((m) => ({ x: m.totalToman / 1_000_000, y: m.score }))}
                  dataKey="y"
                  fill={st.color}
                  stroke="var(--color-surface)"
                  strokeWidth={1.5}
                  shape={st.shape}
                  legendType="none"
                  isAnimationActive={false}
                />
              );
            })}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[13px] text-muted text-center -mt-1">{faBuild.chartAxisBudget}</p>
      {/* legend in the page direction (RTL): shape + name, never colour alone */}
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-[13px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <svg width="16" height="12" viewBox="0 0 16 12" aria-hidden="true" className="shrink-0">
            <line x1="8" y1="0" x2="8" y2="12" stroke="var(--color-brand)" strokeWidth="2" strokeDasharray="3 2" />
          </svg>
          {faBuild.chartLegendBudget}
        </span>
        {markGroups.map((cardId) => {
          const st = MARK_STYLE[cardId] ?? FALLBACK_STYLE;
          return (
            <span key={cardId} className="inline-flex items-center gap-1.5">
              <Swatch shape={st.shape} color={st.color} />
              {titles[cardId] ?? cardId}
            </span>
          );
        })}
      </figcaption>
    </figure>
  );
}
