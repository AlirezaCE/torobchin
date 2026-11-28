"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import LazyBudgetChart from "./LazyBudgetChart";
import RecommendationCard from "./RecommendationCard";
import PartsList from "./PartsList";
import CompatChecklist from "./CompatChecklist";
import BuildFilters from "./BuildFilters";
import DataStatusLine from "./DataStatusLine";
import SampleBanner from "./SampleBanner";
import BuildSummaryHeader, { buildSummaryTitle } from "./BuildSummaryHeader";
import NoResultState from "./NoResultState";
import SwapPanel from "./SwapPanel";
import { absoluteUrl } from "@/lib/site";
import { buildHref, homeHref, partsMapOf, savedBuildUrl, valuesFromRequest } from "@/lib/build-query";
import { consumeFocusResults } from "@/lib/focus-results";
import { faBuild } from "@/lib/fa/build";
import { useExplain } from "@/lib/use-explain";
import { invalidMessage } from "@/lib/invalid-reason";
import type { BuildResponse, Category, InvalidReason, RecCard, SwapCategory } from "@/lib/view-types";

export default function BuildResultsClient({
  response,
  names,
  custom = null,
  customFailed = false,
  customError = null,
}: {
  response: BuildResponse;
  /** game/app id -> Persian name (from /api/meta); covers the no-result h1 */
  names?: Record<string, string>;
  /** the «سیستم شخصی‌سازی‌شده» card (URL `parts=`), shown first and selected */
  custom?: { card: RecCard; explainToken: string } | null;
  /** the `parts=` link was malformed or its parts are gone: show a notice */
  customFailed?: boolean;
  /** why the `parts=` set was refused (400 reason/part), when the API said */
  customError?: { reason: InvalidReason | null; part: Category | null } | null;
}) {
  const { input, dataStatus, chart, diminishingText, noResult, filters } = response;
  const recCards = response.cards;
  const cards = custom ? [custom.card, ...recCards] : recCards;
  const daily = input.usage === "daily";
  const scoreMode = daily || cards[0]?.scoreKind === "index" || cards[0]?.scoreKind === "daily";
  const cardTitles = daily ? faBuild.cardTitlesDaily : faBuild.cardTitles;
  const [selectedCardId, setSelectedCardId] = useState<string>(cards[0]?.id ?? "");
  // one /api/explain call per response (the page remounts this component per
  // response via key); aborted on unmount, StrictMode-safe. The custom card
  // has its own token (same "build" kind, one card).
  const { explanations: recExplanations, loading: recExplaining } = useExplain(
    "build",
    recCards.length > 0 ? response.explainToken : null,
  );
  const { explanations: customExplanations, loading: customExplaining } = useExplain(
    "build",
    custom?.explainToken ?? null,
  );
  const explanationOf = (id: string) => (id === "custom" ? customExplanations : recExplanations)[id];
  const explainingOf = (id: string): boolean => (id === "custom" ? customExplaining : recExplaining);
  const partsRef = useRef<HTMLDivElement>(null);
  // after a part swap the page shows a new response: move focus to its heading
  useEffect(() => {
    if (consumeFocusResults()) document.getElementById("build-heading")?.focus({ preventScroll: false });
  }, []);
  // «تعویض»: the open category + the button that opened it (focus returns there)
  const [swapCategory, setSwapCategory] = useState<SwapCategory | null>(null);
  const swapTrigger = useRef<HTMLElement | null>(null);
  const openSwap = (category: SwapCategory): void => {
    swapTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setSwapCategory(category);
  };
  const closeSwap = (): void => {
    setSwapCategory(null);
    const el = swapTrigger.current;
    if (el) requestAnimationFrame(() => el.focus());
  };

  const selectCard = (id: string): void => {
    setSelectedCardId(id);
    // On phones (< 768px, Tailwind "md") the 3 cards are stacked, so the parts
    // list is far below. Scroll to it, otherwise the click seems to do nothing.
    if (window.matchMedia("(max-width: 767px)").matches) {
      requestAnimationFrame(() => {
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        partsRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      });
    }
  };

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? cards[0] ?? null;
  const selectedParts = useMemo(() => (selectedCard ? partsMapOf(selectedCard.parts) : {}), [selectedCard]);
  const formValues = valuesFromRequest(input);
  const editHref = homeHref(formValues);
  const shareHref = selectedCard ? savedBuildUrl(input, selectedCard.parts) : null;

  const shopNames = recCards.flatMap((c) => c.parts.map((p) => p.shopName));

  // the request in words (same as the h1) for saved-build snapshots
  const known: Record<string, string> = { ...names };
  for (const c of cards) {
    for (const g of c.perGame ?? []) known[g.gameId] = g.nameFa;
    for (const a of c.perApp ?? []) known[a.appId] = a.nameFa;
  }
  const save = { request: input, summary: buildSummaryTitle(input, known) };

  return (
    <div className="flex flex-col gap-4 md:grid md:grid-cols-[240px_minmax(0,1fr)] md:items-start print:block">
      {/* filters: first column = the right (start) side in RTL */}
      <BuildFilters filters={filters} values={formValues} />

    <div className="flex flex-col gap-4 min-w-0">
      <BuildSummaryHeader
        input={input}
        cards={recCards}
        names={names}
        editHref={editHref}
        shareHref={shareHref}
        actionsCard={
          selectedCard
            ? { title: cardTitles[selectedCard.id] ?? selectedCard.id, parts: selectedCard.parts, totalToman: selectedCard.totalToman }
            : null
        }
      />

      <DataStatusLine dataStatus={dataStatus} shopNames={shopNames} />
      {dataStatus.isSample && <SampleBanner />}

      {customFailed && (
        <p role="status" className="print:hidden text-sm leading-6 bg-warn-bg text-warn-ink rounded-lg p-3">
          {customError && invalidMessage(customError.reason, customError.part)
            ? faBuild.customNoticeWhy(invalidMessage(customError.reason, customError.part) ?? "")
            : faBuild.customNotice}
        </p>
      )}
      {custom && (
        <p className="text-sm print:hidden">
          <Link href={buildHref(formValues)} className="text-brand font-bold hover:underline">
            {faBuild.backToRecs}
          </Link>
        </p>
      )}

      {noResult !== null && !custom && <NoResultState cheapestTotal={noResult.cheapestTotal} values={formValues} />}

      {cards.length > 0 && (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4 print:hidden">
          {cards.map((card) => (
            <RecommendationCard
              key={card.id}
              card={card}
              title={cardTitles}
              selected={selectedCard?.id === card.id}
              reference={selectedCard}
              explanation={explanationOf(card.id)?.text}
              explanationMethod={explanationOf(card.id)?.method ?? "template"}
              explanationLoading={explainingOf(card.id)}
              onSelect={selectCard}
              save={save}
            />
          ))}
        </div>
      )}

      {selectedCard && (
        <div ref={partsRef} className="scroll-mt-4">
          <Card>
            <SectionTitle>
              {faBuild.partsTitle(cardTitles[selectedCard.id] ?? selectedCard.id)}
            </SectionTitle>
            <PartsList
              parts={selectedCard.parts}
              totalToman={selectedCard.totalToman}
              budgetToman={input.budgetToman}
              onSwap={openSwap}
            />
          </Card>
          {shareHref && (
            <p className="hidden print:block mt-3 text-[10pt] break-all">
              {faBuild.actions.printedLink} <span dir="ltr">{absoluteUrl(shareHref)}</span>
            </p>
          )}
          {swapCategory && (
            <SwapPanel
              key={`${selectedCard.id}:${swapCategory}`}
              category={swapCategory}
              request={input}
              parts={selectedParts}
              formValues={formValues}
              onClose={closeSwap}
            />
          )}
        </div>
      )}

      {selectedCard && (
        <div className="grid md:grid-cols-2 gap-4 print:hidden">
          <Card>
            <SectionTitle>{faBuild.compatTitle}</SectionTitle>
            <CompatChecklist items={selectedCard.compat} />
          </Card>
          <Card>
            <SectionTitle>{scoreMode ? faBuild.chartTitleIndex : faBuild.chartTitle}</SectionTitle>
            <LazyBudgetChart
              points={chart.points}
              marks={chart.marks}
              budgetToman={chart.budgetToman}
              titles={cardTitles}
              unit={scoreMode ? faBuild.chartUnitScore : faBuild.chartUnitFps}
            />
            {diminishingText && <p className="text-sm text-muted mt-2">{diminishingText}</p>}
          </Card>
        </div>
      )}

      <p className="print:hidden text-sm leading-6 bg-warn-bg text-warn-ink rounded-lg p-3">
        {scoreMode ? faBuild.estimateWarnScore : faBuild.estimateWarn}{" "}
        <Link href="/about" className="text-warn-ink font-bold underline">{faBuild.howWeCalc}</Link>
      </p>
    </div>
    </div>
  );
}
