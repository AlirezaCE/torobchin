"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import Skeleton from "@/components/ui/Skeleton";
import RecommendationCard from "./RecommendationCard";
import PartsList from "./PartsList";
import CompatChecklist from "./CompatChecklist";
import BuildFilters from "./BuildFilters";
import DataStatusLine from "./DataStatusLine";
import SampleBanner from "./SampleBanner";
import BuildSummaryHeader, { buildSummaryTitle } from "./BuildSummaryHeader";
import NoResultState from "./NoResultState";
import SwapPanel from "./SwapPanel";
import { buildHref, homeHref, partsMapOf, valuesFromRequest } from "@/lib/build-query";
import { fa } from "@/lib/fa";
import { useExplain } from "@/lib/use-explain";
import type { BuildResponse, RecCard, SwapCategory } from "@/lib/view-types";

// recharts is heavy and the chart sits below the fold: load it in the browser only
const BudgetChart = dynamic(() => import("./BudgetChart"), {
  ssr: false,
  loading: () => <Skeleton className="h-60 md:h-72 w-full" />,
});

export default function BuildResultsClient({
  response,
  names,
  custom = null,
  customFailed = false,
}: {
  response: BuildResponse;
  /** game/app id -> Persian name (from /api/meta); covers the no-result h1 */
  names?: Record<string, string>;
  /** the «سیستم شخصی‌سازی‌شده» card (URL `parts=`), shown first and selected */
  custom?: { card: RecCard; explainToken: string } | null;
  /** the `parts=` link was malformed or its parts are gone: show a notice */
  customFailed?: boolean;
}) {
  const { input, dataStatus, chart, diminishingText, noResult, filters } = response;
  const recCards = response.cards;
  const cards = custom ? [custom.card, ...recCards] : recCards;
  const daily = input.usage === "daily";
  const scoreMode = daily || cards[0]?.scoreKind === "index" || cards[0]?.scoreKind === "daily";
  const cardTitles = daily ? fa.build.cardTitlesDaily : fa.build.cardTitles;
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

  const shopNames = recCards.flatMap((c) => c.parts.map((p) => p.shopName));

  // the request in words (same as the h1) for saved-build snapshots
  const known: Record<string, string> = { ...names };
  for (const c of cards) {
    for (const g of c.perGame ?? []) known[g.gameId] = g.nameFa;
    for (const a of c.perApp ?? []) known[a.appId] = a.nameFa;
  }
  const save = { request: input, summary: buildSummaryTitle(input, known) };

  return (
    <div className="flex flex-col gap-4 md:grid md:grid-cols-[240px_minmax(0,1fr)] md:items-start">
      {/* filters: first column = the right (start) side in RTL */}
      <BuildFilters filters={filters} values={formValues} />

    <div className="flex flex-col gap-4 min-w-0">
      <BuildSummaryHeader input={input} cards={recCards} names={names} editHref={editHref} />

      <DataStatusLine dataStatus={dataStatus} shopNames={shopNames} />
      {dataStatus.isSample && <SampleBanner />}

      {customFailed && (
        <p role="status" className="text-sm leading-6 bg-warn-bg text-warn-ink rounded-lg p-3">
          {fa.build.customNotice}
        </p>
      )}
      {custom && (
        <p className="text-sm">
          <Link href={buildHref(formValues)} className="text-brand font-bold hover:underline">
            {fa.build.backToRecs}
          </Link>
        </p>
      )}

      {noResult !== null && !custom && <NoResultState cheapestTotal={noResult.cheapestTotal} values={formValues} />}

      {cards.length > 0 && (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {cards.map((card) => (
            <RecommendationCard
              key={card.id}
              card={card}
              title={cardTitles}
              selected={selectedCard?.id === card.id}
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
              {fa.build.partsTitle(cardTitles[selectedCard.id] ?? selectedCard.id)}
            </SectionTitle>
            <PartsList
              parts={selectedCard.parts}
              totalToman={selectedCard.totalToman}
              budgetToman={input.budgetToman}
              onSwap={openSwap}
            />
          </Card>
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
        <div className="grid md:grid-cols-2 gap-4">
          <Card>
            <SectionTitle>{fa.build.compatTitle}</SectionTitle>
            <CompatChecklist items={selectedCard.compat} />
          </Card>
          <Card>
            <SectionTitle>{scoreMode ? fa.build.chartTitleIndex : fa.build.chartTitle}</SectionTitle>
            <BudgetChart
              points={chart.points}
              marks={chart.marks}
              budgetToman={chart.budgetToman}
              titles={cardTitles}
              unit={scoreMode ? fa.build.chartUnitScore : fa.build.chartUnitFps}
            />
            {diminishingText && <p className="text-sm text-muted mt-2">{diminishingText}</p>}
          </Card>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 bg-warn-bg text-warn-ink rounded-lg p-3">
        <p className="text-sm leading-6">
          {scoreMode ? fa.build.estimateWarnScore : fa.build.estimateWarn}{" "}
          <Link href="/about" className="text-brand font-bold">{fa.build.howWeCalc}</Link>
        </p>
        <CopyLinkButton />
      </div>
    </div>
    </div>
  );
}

/** «کپی لینک این سیستم». Clipboard API first; if it is missing or refused
 *  (http, old browsers, permissions) falls back to a hidden textarea +
 *  execCommand, and as a last resort tells the user to copy the address bar. */
function CopyLinkButton() {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const show = (next: "copied" | "failed"): void => {
    setState(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), next === "copied" ? 2000 : 5000);
  };

  const legacyCopy = (text: string): boolean => {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch {
      return false;
    }
  };

  const copy = (): void => {
    const url = window.location.href;
    const clip = navigator.clipboard;
    if (!clip?.writeText) {
      show(legacyCopy(url) ? "copied" : "failed");
      return;
    }
    clip
      .writeText(url)
      .then(() => show("copied"))
      .catch(() => show(legacyCopy(url) ? "copied" : "failed"));
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="neutral" onClick={copy}>
        {fa.build.copyLink}
      </Button>
      <span role="status" className="text-xs font-bold">
        {state === "copied" ? fa.build.copied : state === "failed" ? fa.build.copyFailed : ""}
      </span>
    </div>
  );
}
