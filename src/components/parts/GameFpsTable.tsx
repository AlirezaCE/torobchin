import type { GameFpsRow } from "@/lib/view-types";
import { toFaDigits } from "@/lib/format";
import type { Res } from "@/lib/view-types";

export default function GameFpsTable({
  rows,
  caption,
}: {
  rows: GameFpsRow[];
  caption: string;
}) {
  const cols: Res[] = ["1080p", "1440p"];
  return (
    <div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-divider">
            <th className="py-2 text-start text-muted font-normal">بازی</th>
            {cols.map((c) => (
              <th key={c} className="py-2 text-end text-muted font-normal">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.gameId} className="border-b border-divider">
              <td className="py-2 text-ink">{r.nameFa}</td>
              {cols.map((c) => (
                <td key={c} className="py-2 text-end font-bold text-ink">
                  {toFaDigits(r.fps[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-muted mt-2">{caption}</p>
    </div>
  );
}
