import Link from "next/link";
import { AlertTriangle } from "lucide-react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import AiExplanation from "@/components/build/AiExplanation";
import { faBuild } from "@/lib/fa/build";
import { faCategories } from "@/lib/fa/common";
import { faUpgrade } from "@/lib/fa/upgrade";
import { formatDecimalFa, formatToman, toFaDigits } from "@/lib/format";
import { upgradeMaxGainLabel } from "@/lib/view-types";
import type { UpgradeResultCard } from "@/lib/view-types";

export default function UpgradeResult({
  card,
  explanation,
  explanationMethod = "template",
  explanationLoading = false,
}: {
  card: UpgradeResultCard;
  explanation?: string;
  explanationMethod?: "llm" | "template";
  explanationLoading?: boolean;
}) {
  return (
    <div className="bg-surface rounded-lg p-4 flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="target">{faUpgrade.kind[card.kind] ?? card.kind}</Badge>
        {card.maxGain && <Badge variant="value">{upgradeMaxGainLabel}</Badge>}
      </div>
      <p className="text-base font-bold text-ink" dir="auto">{card.title}</p>
      <div className="flex flex-wrap items-baseline gap-3">
        <span className="text-xl font-bold text-ink">{formatToman(card.costToman)}</span>
        <span className="text-sm font-bold text-ok-ink">{faUpgrade.gain(toFaDigits(Math.round(card.gainPct)))}</span>
        <span className="text-[13px] text-muted">
          {faUpgrade.gainPerMillion(formatDecimalFa(card.gainPerMillion, 2))}
        </span>
      </div>

      <div className="flex flex-col gap-1">
        {card.perGame.map((pg) => (
          <div key={pg.gameId} className="flex items-center justify-between text-sm">
            <span className="text-ink">{pg.nameFa}</span>
            <span>
              <span className="text-muted">{toFaDigits(pg.oldFps)}</span>
              <span className="text-muted px-1">←</span>
              <span className="font-bold text-ink">{faBuild.fpsLine(toFaDigits(pg.newFps))}</span>
            </span>
          </div>
        ))}
        {(card.perApp ?? []).map((pa) => (
          <div key={pa.appId} className="flex items-center justify-between text-sm">
            <span className="text-ink">{pa.nameFa}</span>
            <span>
              <span className="text-muted">{pa.oldScore === null ? "—" : toFaDigits(pa.oldScore)}</span>
              <span className="text-muted px-1">←</span>
              <span className="font-bold text-ink">{faUpgrade.appScore(toFaDigits(pa.newScore))}</span>
            </span>
          </div>
        ))}
      </div>

      <div className="border-t border-divider pt-2">
        {card.parts.map((part) => (
          <div key={part.productId} className="flex items-center justify-between gap-2 py-2 border-b border-divider">
            <div className="min-w-0">
              <p className="text-[13px] text-muted">{faCategories[part.category] ?? part.category}</p>
              {/* productId is a catalogue product: its page has offers, price history and specs */}
              <Link
                href={`/part/${encodeURIComponent(part.productId)}`}
                className="block text-sm text-ink truncate hover:text-brand hover:underline"
                dir="auto"
                title={part.name}
              >
                {part.name}
              </Link>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="text-sm font-bold text-ink">{formatToman(part.priceToman)}</span>
              <Button variant="solid-sm" href={part.url} external ariaLabel={`${faBuild.buy} ${part.name}`}>{faBuild.buy}</Button>
            </div>
          </div>
        ))}
      </div>

      {card.warnings.length > 0 && (
        <ul className="flex flex-col gap-1">
          {card.warnings.map((w, i) => (
            <li key={i} className="flex gap-2 text-sm text-warn-ink">
              <AlertTriangle size={16} className="shrink-0 mt-1" aria-hidden="true" />
              <span>{w}</span>
            </li>
          ))}
        </ul>
      )}

      <AiExplanation
        text={explanation ?? card.explanation}
        method={explanationMethod}
        loading={explanationLoading}
      />
    </div>
  );
}
