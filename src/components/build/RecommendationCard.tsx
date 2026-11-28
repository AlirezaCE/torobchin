import { Check } from "lucide-react";
import Badge, { type BadgeVariant } from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import AiExplanation from "./AiExplanation";
import SaveBuildButton from "./SaveBuildButton";
import { fa } from "@/lib/fa";
import { formatMillions, formatToman, toFaDigits } from "@/lib/format";
import { specRowsOf } from "@/lib/saved-builds";
import type { BuildRequest, CardSpecs, RecCard } from "@/lib/view-types";

/** WHAT each part is (from product fields, not names): رم / حافظه / پردازنده / کارت گرافیک.
 *  The rows come from specRowsOf (shared with saved-build snapshots). */
function SpecRows({ specs }: { specs: CardSpecs }) {
  const rows = specRowsOf(specs);
  return (
    <dl className="flex flex-col gap-1 text-sm">
      {rows.map((r) => (
        <div key={r.label} className="flex items-baseline justify-between gap-3 border-b border-divider pb-1 last:border-0">
          <dt className="text-muted shrink-0">{r.label}</dt>
          <dd className="text-ink font-bold text-left min-w-0 truncate">
            {/* names start with Latin letters — isolate them so the row stays RTL */}
            {r.latin ? <bdi>{r.value}</bdi> : r.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** The core number of the card: «کانتر استرایک ۲ — ۲۰۸ فریم» per game,
 *  «تدوین ویدیو — مناسب» per app. Daily mode shows nothing here. */
const LEVEL_VARIANT: Record<string, BadgeVariant> = { basic: "neutral", suitable: "value", pro: "best" };

function Workload({ card }: { card: RecCard }) {
  if (card.scoreKind === "daily") return null;
  const games = card.perGame ?? [];
  const apps = card.perApp ?? [];
  if (games.length === 0 && apps.length === 0) return null;
  return (
    <ul className="flex flex-col gap-1 bg-subtle rounded-md px-3 py-2 text-sm">
      {games.map((g) => (
        <li key={g.gameId} className="flex items-center justify-between gap-3">
          <span className="text-ink min-w-0 truncate">{g.nameFa}</span>
          <span className="flex items-center gap-1.5 shrink-0">
            {g.vramShort && <Badge variant="danger">{fa.build.vramShort}</Badge>}
            {g.approx && <span className="text-[11px] text-muted">{fa.build.approxBadge}</span>}
            <span className="font-bold text-ink">{fa.build.fpsLine(toFaDigits(Math.round(g.fps)))}</span>
          </span>
        </li>
      ))}
      {apps.map((a) => (
        <li key={a.appId} className="flex items-center justify-between gap-3">
          <span className="text-ink min-w-0 truncate">{a.nameFa}</span>
          {a.level ? (
            <Badge variant={LEVEL_VARIANT[a.level.id] ?? "neutral"}>{a.level.nameFa}</Badge>
          ) : (
            <span className="font-bold text-ink shrink-0">{fa.upgrade.appScore(toFaDigits(Math.round(a.score)))}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

export default function RecommendationCard({
  card,
  title = fa.build.cardTitles,
  selected,
  explanation,
  explanationMethod = "template",
  explanationLoading = false,
  onSelect,
  save,
}: {
  card: RecCard;
  title?: Record<string, string>; // card names (daily mode: «بیشترین عملکرد»)
  selected: boolean;
  explanation?: string;
  explanationMethod?: "llm" | "template";
  explanationLoading?: boolean;
  onSelect: (id: string) => void;
  /** enables the «ذخیره» toggle: the request + its h1 for the snapshot */
  save?: { request: BuildRequest; summary: string };
}) {
  const scoreMode = card.scoreKind === "index" || card.scoreKind === "daily";
  return (
    <div
      aria-current={selected ? "true" : undefined}
      className={`bg-surface rounded-lg p-4 h-full flex flex-col gap-3 ${
        selected ? "outline outline-2 outline-brand" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {card.badges.map((b) => (
            <Badge key={b} variant={b}>{title[b] ?? b}</Badge>
          ))}
        </div>
        {save && (
          <div className="shrink-0 -mt-1">
            <SaveBuildButton
              card={card}
              request={save.request}
              title={title[card.id] ?? card.id}
              summary={save.summary}
            />
          </div>
        )}
      </div>
      <p className="text-xl font-bold text-ink">{formatToman(card.totalToman)}</p>
      <Workload card={card} />
      {card.specs && <SpecRows specs={card.specs} />}
      {card.id === "stretch" && card.extraToman !== null && card.gainPct !== null && (
        <p className="text-sm text-warn-ink">
          {(scoreMode ? fa.build.stretchLineScore : fa.build.stretchLine)(
            formatMillions(card.extraToman),
            toFaDigits(card.gainPct),
          )}
        </p>
      )}
      {card.limiter !== null && card.scoreKind !== "daily" && (
        <div>
          <Badge>{fa.limiter[card.limiter] ?? card.limiter}</Badge>
        </div>
      )}
      <AiExplanation
        text={explanation ?? card.explanation}
        method={explanationMethod}
        loading={explanationLoading}
      />
      <div className="mt-auto">
        {selected ? (
          // a state, not a second red action: the red outline + this line say
          // «these are the parts below»; the only filled action stays elsewhere
          <p className="flex items-center justify-center gap-1.5 h-8 pointer-coarse:h-11 text-sm font-bold text-brand">
            <Check size={16} aria-hidden="true" />
            {fa.build.selected}
          </p>
        ) : (
          <Button variant="outline" fullWidth onClick={() => onSelect(card.id)}>
            {fa.build.showParts}
          </Button>
        )}
      </div>
    </div>
  );
}
