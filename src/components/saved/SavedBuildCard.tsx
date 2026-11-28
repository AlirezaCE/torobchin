"use client";

import type { ReactNode } from "react";
import Badge, { type BadgeVariant } from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import { faBuild } from "@/lib/fa/build";
import { faSaved } from "@/lib/fa/saved";
import { faUpgrade } from "@/lib/fa/upgrade";
import { formatToman, relativeTimeFa, toFaDigits } from "@/lib/format";
import { goneText, plainBuildHref, todayText, type RepriceResult } from "@/lib/reprice";
import type { RepriceState } from "@/lib/use-reprice";
import type { SavedBuild } from "@/lib/saved-builds";

const CARD_VARIANT: Record<string, BadgeVariant> = { value: "value", best: "best", stretch: "stretch", target: "target" };
const LEVEL_VARIANT: Record<string, BadgeVariant> = { basic: "neutral", suitable: "value", pro: "best" };

/** Exact save date for the tooltip, e.g. «۷ آذر ۱۴۰۵، ۱۴:۳۰». */
function exactDateFa(iso: string): string {
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
  } catch {
    return iso;
  }
}

/** Compact snapshot of a saved recommendation card (prices of the save date). */
export default function SavedBuildCard({
  build,
  selected,
  selectDisabled,
  showCompare,
  onToggleCompare,
  onRemove,
  today,
  todayState,
}: {
  build: SavedBuild;
  selected: boolean;
  selectDisabled: boolean;
  showCompare: boolean;
  onToggleCompare: () => void;
  onRemove: () => void;
  /** today's re-priced total (or why there is none); undefined = not checked */
  today?: RepriceResult;
  todayState?: RepriceState;
}) {
  const name = `${build.title} — ${build.summary}`;
  const checkboxId = `cmp-${build.id}`;
  return (
    <article
      aria-label={name}
      className={`bg-surface rounded-lg p-4 h-full flex flex-col gap-3 ${selected ? "outline outline-2 outline-select" : ""}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={CARD_VARIANT[build.badge] ?? "neutral"}>{build.title}</Badge>
            <time dateTime={build.savedAt} title={exactDateFa(build.savedAt)} className="text-[13px] text-muted">
              {faSaved.savedAgo(relativeTimeFa(new Date(build.savedAt)))}
            </time>
          </div>
          <h2 className="text-sm font-bold text-ink leading-6">{build.summary}</h2>
        </div>
        {showCompare && (
          <label
            htmlFor={checkboxId}
            className={`shrink-0 flex items-center gap-1.5 pointer-coarse:min-h-11 text-sm ${
              selectDisabled ? "text-disabled cursor-not-allowed" : "text-ink cursor-pointer"
            }`}
          >
            <input
              id={checkboxId}
              type="checkbox"
              className="w-4 h-4"
              checked={selected}
              disabled={selectDisabled}
              onChange={onToggleCompare}
            />
            {faSaved.compareCheck}
            <span className="sr-only"> {name}</span>
          </label>
        )}
      </div>

      <div>
        <p className="text-xl font-bold text-ink">{formatToman(build.totalToman)}</p>
        <TodayLine build={build} today={today} state={todayState} />
      </div>

      {(build.perGame.length > 0 || build.perApp.length > 0) && (
        <ul className="flex flex-col gap-1 bg-subtle rounded-md px-3 py-2 text-sm">
          {build.perGame.map((g) => (
            <li key={g.gameId} className="flex items-center justify-between gap-3">
              <span className="text-ink min-w-0 truncate">{g.nameFa}</span>
              <span className="flex items-center gap-1.5 shrink-0">
                {g.approx && <span className="text-[13px] text-muted">{faBuild.approxBadge}</span>}
                <span className="font-bold text-ink">{faBuild.fpsLine(toFaDigits(g.fps))}</span>
              </span>
            </li>
          ))}
          {build.perApp.map((a) => (
            <li key={a.appId} className="flex items-center justify-between gap-3">
              <span className="text-ink min-w-0 truncate">{a.nameFa}</span>
              {a.levelFa ? (
                <Badge variant={LEVEL_VARIANT[a.levelId ?? ""] ?? "neutral"}>{a.levelFa}</Badge>
              ) : (
                <span className="font-bold text-ink shrink-0">{faUpgrade.appScore(toFaDigits(a.score))}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      {build.specs.length > 0 && (
        <dl className="flex flex-col gap-1 text-sm">
          {build.specs.map((r) => (
            <div key={r.key} className="flex items-baseline justify-between gap-3 border-b border-divider pb-1 last:border-0">
              <dt className="text-muted shrink-0">{r.label}</dt>
              <dd className="text-ink font-bold text-end min-w-0 truncate" title={r.value}>
                {r.latin ? <bdi>{r.value}</bdi> : r.value}
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="mt-auto flex items-center gap-2">
        <div className="flex-1">
          <Button variant="outline" fullWidth href={build.url} ariaLabel={faSaved.openAria(name)}>
            {faSaved.open}
          </Button>
        </div>
        <Button variant="neutral" onClick={onRemove} ariaLabel={faSaved.removeAria(name)}>
          {faSaved.remove}
        </Button>
      </div>
    </article>
  );
}

/** «امروز: X تومان — N میلیون ارزان‌تر از روز ذخیره», or why today's price is
 *  missing. The status text sits in a polite live region that is always there. */
function TodayLine({ build, today, state }: { build: SavedBuild; today?: RepriceResult; state?: RepriceState }) {
  let body: ReactNode = null;
  if (today?.kind === "ok") {
    const v = todayText(build.totalToman, today.totalToman);
    const tone = v.tone === "cheaper" ? "text-ok-ink" : v.tone === "pricier" ? "text-warn-ink" : "text-muted";
    body = <p className={`text-[13px] leading-5 font-bold ${tone}`}>{v.text}</p>;
  } else if (today?.kind === "gone") {
    body = (
      <div className="flex flex-col items-start gap-1.5 mt-1">
        <p className="text-[13px] leading-5 font-bold text-warn-ink">{goneText(today)}</p>
        <Button variant="outline" href={plainBuildHref(build)}>
          {faSaved.today.openWithout}
        </Button>
      </div>
    );
  } else if (state === "loading") {
    body = <p className="text-[13px] leading-5 text-muted">{faSaved.today.loading}</p>;
  } else if (state === "rate-limited") {
    body = <p className="text-[13px] leading-5 text-muted">{faSaved.today.rateLimited}</p>;
  } else if (state === "failed") {
    body = <p className="text-[13px] leading-5 text-muted">{faSaved.today.failed}</p>;
  }
  return (
    <div role="status" aria-live="polite" className="min-h-0">
      {body}
    </div>
  );
}
