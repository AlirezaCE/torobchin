import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import BuildActions, { type ActionsCard } from "./BuildActions";
import { faBuild } from "@/lib/fa/build";
import { faHome } from "@/lib/fa/home";
import { toFaDigits } from "@/lib/format";
import type { BuildRequest, RecCard } from "@/lib/view-types";

/** «سیستم ۳۰۰ میلیونی برای کانتر استرایک ۲ و وارزون» — the page's h1. */
export function buildSummaryTitle(input: BuildRequest, names: Record<string, string>): string {
  const m = Math.round(input.budgetToman / 1_000_000);
  const budget = m === 1000 ? faBuild.summaryBudgetBillion : faBuild.summaryBudget(toFaDigits(m));
  if (input.usage === "daily") return faBuild.summaryTitle(budget, faBuild.usageDaily);
  const items = [...input.games, ...(input.apps ?? [])].map((id) => names[id] ?? id);
  if (items.length === 0) return faBuild.summaryTitle(budget, faBuild.summaryGaming);
  return faBuild.summaryTitle(budget, faBuild.summaryJoin(items));
}

/** Results-page header: h1 with the request in words, the remaining choices
 *  as chips, and «ویرایش» back to the home form. Game/app names come from the
 *  cards; `names` (e.g. from /api/meta) covers the no-result case. */
export default function BuildSummaryHeader({
  input,
  cards,
  names = {},
  editHref,
  shareHref = null,
  actionsCard = null,
}: {
  input: BuildRequest;
  cards: RecCard[];
  names?: Record<string, string>;
  editHref: string;
  /** path that reopens the selected system exactly (copied by «کپی لینک») */
  shareHref?: string | null;
  /** the selected system, for «کپی لیست قطعات» / «اشتراک‌گذاری» / «چاپ» */
  actionsCard?: ActionsCard | null;
}) {
  const known: Record<string, string> = { ...names };
  for (const c of cards) {
    for (const g of c.perGame ?? []) known[g.gameId] = g.nameFa;
    for (const a of c.perApp ?? []) known[a.appId] = a.nameFa;
  }
  const hasGames = input.games.length > 0 && input.usage !== "daily";
  const ram = input.ramGb ?? (input.ram32 ? 32 : 16);
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        {/* tabIndex -1: focus lands here after a part swap (see lib/focus-results) */}
        <h1 id="build-heading" tabIndex={-1} className="text-lg md:text-xl font-bold text-ink leading-8 focus:outline-none">
          {buildSummaryTitle(input, known)}
        </h1>
        <div className="shrink-0 flex flex-wrap items-center gap-2 print:hidden">
          <Button variant="neutral" href={editHref}>
            {faBuild.edit}
          </Button>
          <BuildActions href={shareHref} card={actionsCard} />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {hasGames && <Badge>{input.resolution === "1080p" ? faHome.res1080 : faHome.res1440}</Badge>}
        {hasGames && input.targetFps !== null && <Badge>{faHome.targetChip(toFaDigits(input.targetFps))}</Badge>}
        <Badge>{faHome.ramGb(toFaDigits(ram))}</Badge>
      </div>
    </div>
  );
}
