"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { fa } from "@/lib/fa";
import { formatToman, toFaDigits } from "@/lib/format";
import type { HistoryPoint } from "@/lib/view-types";

export default function PriceHistoryChart({ points }: { points: HistoryPoint[] }) {
  const data = points.map((p) => ({
    date: p.date.slice(5).replace("-", "/"),
    minPrice: p.minPrice,
  }));
  const prices = points.map((p) => p.minPrice);
  const summary =
    prices.length > 0
      ? fa.part.historyAria(
          toFaDigits(points.length),
          formatToman(Math.min(...prices)),
          formatToman(Math.max(...prices)),
        )
      : fa.part.noHistory;
  return (
    <div>
      <p className="text-[11px] text-muted mb-1">{fa.part.historyAxis}</p>
      <div className="h-60 md:h-80 w-full" dir="ltr" role="img" aria-label={summary}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 16 }} accessibilityLayer={false}>
            <XAxis
              dataKey="date"
              tickFormatter={(v: string) => toFaDigits(v)}
              tick={{ fontSize: 12, fill: "var(--color-muted)" }}
            />
            <YAxis
              tickFormatter={(v: number) => toFaDigits(Math.round(v / 1_000_000))}
              tick={{ fontSize: 12, fill: "var(--color-muted)" }}
              width={48}
            />
            <Tooltip
              formatter={(value) => [formatToman(Number(value)), ""]}
              labelFormatter={(l) => toFaDigits(String(l))}
              contentStyle={{
                direction: "rtl",
                fontSize: 12,
                borderRadius: 8,
                border: "1px solid var(--color-line)",
                backgroundColor: "var(--color-surface)",
                color: "var(--color-ink)",
              }}
            />
            <Line type="monotone" dataKey="minPrice" stroke="var(--color-action)" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
