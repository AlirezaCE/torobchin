// Scale and layout maths of the price-history chart (an inline SVG drawn on
// the server, see components/parts/PriceHistoryChart.tsx). Pure and unit-tested.
import { toFaDigits } from "@/lib/format";

export type PricePoint = { date: string; minPrice: number };

/** Axis range around the data (NOT from zero): 12% of the spread on each side,
 *  at least 1% of the price; a flat series gets 3% so the line sits mid-chart. */
export function paddedDomain(min: number, max: number): [number, number] {
  const spread = max - min;
  const pad = spread > 0 ? Math.max(spread * 0.12, max * 0.01) : Math.max(max * 0.03, 1000);
  return [Math.max(0, min - pad), max + pad];
}

/** 3-5 "nice" gridline values (1/2/2.5/5 x 10^k) inside [lo, hi], ascending. */
export function niceTicks(lo: number, hi: number, target = 4): { ticks: number[]; step: number } {
  const range = hi - lo;
  if (!(range > 0)) return { ticks: [lo], step: 0 };
  const stepFor = (rough: number): number => {
    const mag = 10 ** Math.floor(Math.log10(rough));
    const norm = rough / mag;
    return (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
  };
  const collect = (step: number): number[] => {
    const out: number[] = [];
    const first = Math.ceil(lo / step - 1e-9);
    for (let i = first; i * step <= hi + step * 1e-9; i++) out.push(Math.round(i * step * 1e6) / 1e6);
    return out;
  };
  let step = stepFor(range / (target - 1));
  let ticks = collect(step);
  for (let guard = 0; ticks.length < 3 && guard < 4; guard++) {
    step /= 2;
    ticks = collect(step);
  }
  for (let guard = 0; ticks.length > 5 && guard < 4; guard++) {
    step *= 2;
    ticks = collect(step);
  }
  return { ticks, step };
}

/** A price in millions of toman with just enough decimals for the tick step:
 *  21_400_000 -> "۲۱٫۴". Persian digits. */
export function millionsLabel(value: number, step: number): string {
  const stepM = step / 1_000_000;
  const decimals = stepM > 0 ? Math.min(3, Math.max(0, Math.ceil(-Math.log10(stepM) - 1e-9))) : 1;
  const m = (value / 1_000_000).toFixed(decimals);
  return toFaDigits(m.includes(".") ? m.replace(/0+$/, "").replace(/\.$/, "") : m).replace(".", "٫");
}

/** «۲۴ مهر» (Jalali, short month + day) for an ISO date; the ISO tail if ICU lacks the calendar. */
export function jalaliShort(date: string): string {
  const d = new Date(`${date.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return toFaDigits(date.slice(5, 10).replace("-", "/"));
  try {
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", { month: "short", day: "numeric", timeZone: "UTC" }).format(d);
  } catch {
    return toFaDigits(date.slice(5, 10).replace("-", "/"));
  }
}

export type ChartGeometry = {
  width: number;
  height: number;
  plot: { left: number; right: number; top: number; bottom: number };
  min: number;
  max: number;
  domain: [number, number];
  ticks: { value: number; y: number; label: string }[];
  points: { x: number; y: number; date: string; price: number }[];
  /** evenly spaced dates for the x axis (first and last always included) */
  xLabels: { x: number; date: string }[];
};

type Margins = { left: number; right: number; top: number; bottom: number };

/** Geometry for a width x height viewBox, or null with fewer than 2 points. */
export function buildChart(
  data: PricePoint[],
  width: number,
  height: number,
  margins: Margins = { left: 44, right: 14, top: 10, bottom: 26 },
  maxXLabels = 4,
): ChartGeometry | null {
  if (data.length < 2) return null;
  const sorted = [...data].sort((a, b) => a.date.localeCompare(b.date));
  const prices = sorted.map((p) => p.minPrice);
  const min = Math.min(...prices);
  const max = Math.max(...prices);
  const domain = paddedDomain(min, max);
  const { ticks: tickValues, step } = niceTicks(domain[0], domain[1]);
  const plot = {
    left: margins.left,
    right: width - margins.right,
    top: margins.top,
    bottom: height - margins.bottom,
  };
  const y = (v: number): number => plot.bottom - ((v - domain[0]) / (domain[1] - domain[0])) * (plot.bottom - plot.top);

  // x by real time; if a date does not parse (or all are equal) by position
  const times = sorted.map((p) => Date.parse(`${p.date.slice(0, 10)}T00:00:00Z`));
  const t0 = times[0];
  const t1 = times[times.length - 1];
  const byTime = times.every((t) => Number.isFinite(t)) && t1 > t0;
  const x = (i: number): number =>
    plot.left + (byTime ? (times[i] - t0) / (t1 - t0) : i / (sorted.length - 1)) * (plot.right - plot.left);

  const points = sorted.map((p, i) => ({ x: x(i), y: y(p.minPrice), date: p.date, price: p.minPrice }));
  const labelCount = Math.min(maxXLabels, sorted.length);
  const xLabels = Array.from({ length: labelCount }, (_, k) => {
    const i = Math.round((k * (sorted.length - 1)) / (labelCount - 1));
    return { x: points[i].x, date: sorted[i].date };
  });
  return {
    width,
    height,
    plot,
    min,
    max,
    domain,
    ticks: tickValues.map((value) => ({ value, y: y(value), label: millionsLabel(value, step) })),
    points,
    xLabels,
  };
}
