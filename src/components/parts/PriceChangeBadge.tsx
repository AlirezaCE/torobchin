import { TrendingDown, TrendingUp } from "lucide-react";
import type { PriceChangeView } from "@/lib/price-change";

/** «۴٫۲٪ ارزان‌تر از ۳۰ روز پیش» — ok colours when cheaper, warn colours when
 *  pricier. `compact` (catalogue cards) drops the «از ۳۰ روز پیش» part into the
 *  tooltip. The arrow is decoration: the words carry the meaning. */
export default function PriceChangeBadge({ view, compact = false }: { view: PriceChangeView; compact?: boolean }) {
  const cheaper = view.tone === "cheaper";
  const Icon = cheaper ? TrendingDown : TrendingUp;
  return (
    <span
      title={compact ? view.title : undefined}
      className={`inline-flex items-center gap-1 min-h-6 px-2 py-0.5 rounded-2xl text-[13px] leading-5 ${
        cheaper ? "bg-ok-bg text-ok-ink" : "bg-warn-bg text-warn-ink"
      }`}
    >
      <Icon size={14} aria-hidden="true" />
      {compact ? view.shortText : view.text}
    </span>
  );
}
