import type { GameFpsRow, Res } from "@/lib/view-types";
import { faPart } from "@/lib/fa/part";
import { toFaDigits } from "@/lib/format";

/** the bar is full at this many fps */
const BAR_FULL_FPS = 144;

/** <30 danger, 30-59 warn, >=60 ok */
function band(fps: number): string {
  return fps < 30 ? "bg-danger" : fps < 60 ? "bg-warn" : "bg-ok";
}

function FpsCell({ fps }: { fps: number }) {
  const pct = Math.max(0, Math.min(100, (fps / BAR_FULL_FPS) * 100));
  return (
    <div className="flex items-center justify-end gap-2">
      <span className="w-9 text-end font-bold text-ink">{toFaDigits(fps)}</span>
      <span className="w-16 sm:w-24 h-1.5 rounded-full bg-subtle overflow-hidden" aria-hidden="true">
        <span className={`block h-full rounded-full ${band(fps)}`} style={{ width: `${pct}%` }} />
      </span>
    </div>
  );
}

export default function GameFpsTable({
  rows,
  caption,
}: {
  rows: GameFpsRow[];
  caption: string;
}) {
  const cols: Res[] = ["1080p", "1440p"];
  return (
    <div className="max-w-[560px]">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-divider">
            <th scope="col" className="py-2 text-start text-muted font-normal">{faPart.gameCol}</th>
            {cols.map((c) => (
              <th key={c} scope="col" className="py-2 text-end text-muted font-normal">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.gameId} className="border-b border-divider">
              <th scope="row" className="py-2 text-start text-ink font-normal">{r.nameFa}</th>
              {cols.map((c) => (
                <td key={c} className="py-2">
                  <FpsCell fps={r.fps[c]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[13px] text-muted mt-2">{caption}</p>
      <p className="text-[13px] text-muted">{faPart.fpsLegend}</p>
    </div>
  );
}
