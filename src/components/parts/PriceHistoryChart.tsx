// Price history as a dependency-free inline SVG, drawn on the server (no
// chart library, nothing to hydrate). The maths lives in lib/price-chart.ts.
// Two layouts (phone 160px / desktop 200px tall) share one set of numbers.
import { faPart } from "@/lib/fa/part";
import { formatToman, toFaDigits } from "@/lib/format";
import { buildChart, jalaliShort, type ChartGeometry } from "@/lib/price-chart";
import type { HistoryPoint } from "@/lib/view-types";

const DESKTOP = { width: 720, height: 200, margins: { left: 40, right: 16, top: 10, bottom: 26 }, labels: 4 };
const PHONE = { width: 320, height: 160, margins: { left: 34, right: 14, top: 10, bottom: 26 }, labels: 3 };

function fullDate(date: string): string {
  try {
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", { day: "numeric", month: "long", timeZone: "UTC" }).format(
      new Date(`${date.slice(0, 10)}T00:00:00Z`),
    );
  } catch {
    return date;
  }
}

function Svg({ g, className, label }: { g: ChartGeometry; className: string; label: string }) {
  const line = g.points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const last = g.points.length - 1;
  return (
    <svg
      viewBox={`0 0 ${g.width} ${g.height}`}
      className={`w-full h-auto ${className}`}
      role="img"
      aria-label={label}
      style={{ maxHeight: g.height }}
    >
      {/* gridlines + price labels (millions of toman) */}
      {g.ticks.map((t) => (
        <g key={t.value}>
          <line
            x1={g.plot.left}
            x2={g.plot.right}
            y1={t.y}
            y2={t.y}
            stroke="var(--color-line)"
            strokeOpacity="0.7"
            strokeWidth="1"
          />
          <text x={g.plot.left - 6} y={t.y + 4} textAnchor="end" fontSize="12" className="fill-muted">
            {t.label}
          </text>
        </g>
      ))}
      {/* x labels: Jalali dates */}
      {g.xLabels.map((l, i) => (
        <text
          key={l.date}
          x={l.x}
          y={g.height - 6}
          textAnchor={i === 0 ? "start" : i === g.xLabels.length - 1 ? "end" : "middle"}
          fontSize="12"
          className="fill-muted"
        >
          {jalaliShort(l.date)}
        </text>
      ))}
      <polyline
        points={line}
        fill="none"
        stroke="var(--color-info)"
        strokeWidth="2"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      {/* one dot per sample; the title shows date + price on hover / long-press */}
      {g.points.map((p, i) => (
        <g key={p.date}>
          <title>{faPart.historyPoint(fullDate(p.date), formatToman(p.price))}</title>
          <circle cx={p.x} cy={p.y} r="8" fill="transparent" />
          <circle cx={p.x} cy={p.y} r={i === last ? 4 : 2.5} fill="var(--color-info)" />
        </g>
      ))}
    </svg>
  );
}

export default function PriceHistoryChart({ points }: { points: HistoryPoint[] }) {
  const desktop = buildChart(points, DESKTOP.width, DESKTOP.height, DESKTOP.margins, DESKTOP.labels);
  const phone = buildChart(points, PHONE.width, PHONE.height, PHONE.margins, PHONE.labels);
  if (!desktop || !phone) return <p className="text-sm text-muted">{faPart.noHistory}</p>;
  const label = faPart.historyAria(toFaDigits(points.length), formatToman(desktop.min), formatToman(desktop.max));
  return (
    <div>
      <p className="text-[13px] text-muted mb-1">{faPart.historyAxis}</p>
      <div dir="ltr" className="max-w-[720px]">
        <Svg g={desktop} className="hidden sm:block" label={label} />
        <Svg g={phone} className="sm:hidden" label={label} />
      </div>
      <p className="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-sm text-ink">
        <span>{faPart.historyMin(formatToman(desktop.min))}</span>
        <span>{faPart.historyMax(formatToman(desktop.max))}</span>
      </p>
    </div>
  );
}
