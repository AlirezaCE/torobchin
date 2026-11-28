import Badge from "@/components/ui/Badge";
import { faBuild } from "@/lib/fa/build";
import { toFaDigits } from "@/lib/format";

export type FpsBarRow = {
  gameId: string;
  nameFa: string;
  fps: number;
  low: number;
  high: number;
  vramShort: boolean;
  /** tier-estimated game — the numbers come from a demand tier, not benchmarks */
  approx?: boolean;
};

/** Bar color. Without a target: blue. With a target: green = reaches it,
 *  yellow = within 15% below it, red = more than 15% below it. */
function barColor(fps: number, target: number | null): string {
  if (target === null) return "bg-info";
  if (fps >= target) return "bg-ok";
  if (fps >= target * 0.85) return "bg-warn";
  return "bg-danger";
}

export default function FpsBars({
  rows,
  target = null,
}: {
  rows: FpsBarRow[];
  target?: number | null; // the user's target FPS, or null for «بدون هدف»
}) {
  // The longest bar (or the target line) uses ~90% of the width, so values are
  // easy to compare and a 300 fps game does not look the same as a 240 fps one.
  const scaleMax = Math.max(60, target ?? 0, ...rows.map((r) => r.high)) * 1.1;
  const pct = (v: number): number => Math.min(Math.max(v / scaleMax, 0), 1) * 100;

  return (
    <div className="flex flex-col gap-3">
      {rows.map((row) => (
        <div key={row.gameId}>
          <div className="flex items-center justify-between">
            <span className="text-sm text-ink">{row.nameFa}</span>
            <span className="flex items-center gap-2">
              <span className="text-sm font-bold text-ink">{faBuild.fpsApprox(toFaDigits(row.fps))}</span>
              {row.approx && <Badge variant="estimated">{faBuild.approxBadge}</Badge>}
              {row.vramShort && <Badge variant="danger">{faBuild.vramShort}</Badge>}
            </span>
          </div>
          <div className="relative h-2 bg-subtle rounded-full mt-1" aria-hidden="true">
            {/* light band = the possible range (low..high) */}
            <div
              className="absolute inset-y-0 bg-line rounded-full"
              style={{ insetInlineStart: `${pct(row.low)}%`, width: `${pct(row.high) - pct(row.low)}%` }}
            />
            {/* solid bar = the estimate */}
            <div
              className={`absolute inset-y-0 start-0 rounded-full ${barColor(row.fps, target)}`}
              style={{ width: `${pct(row.fps)}%` }}
            />
            {/* dark line = the user's target */}
            {target !== null && (
              <div className="absolute -top-1 -bottom-1 w-0.5 bg-ink" style={{ insetInlineStart: `${pct(target)}%` }} />
            )}
          </div>
          {/* visible on phones too (the old version hid this in a hover tooltip) */}
          <p className="text-[13px] text-muted mt-1">{faBuild.fpsRange(toFaDigits(row.low), toFaDigits(row.high))}</p>
        </div>
      ))}
      {target !== null && <p className="text-[13px] text-muted">{faBuild.fpsTargetLegend(toFaDigits(target))}</p>}
    </div>
  );
}
