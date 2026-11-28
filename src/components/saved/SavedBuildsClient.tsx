"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import SavedBuildCard from "./SavedBuildCard";
import CompareTable, { type CompareColumn } from "./CompareTable";
import { copyText } from "@/lib/clipboard";
import { savedCompareHref, todayColumn } from "@/lib/reprice";
import { useReprice } from "@/lib/use-reprice";
import { faBuild } from "@/lib/fa/build";
import { faSaved } from "@/lib/fa/saved";
import { toFaDigits } from "@/lib/format";
import { MAX_COMPARE } from "@/lib/saved-builds";
import { deleteSavedBuild, useHydrated, useSavedBuilds, useSavedBuildsAvailable } from "@/lib/use-saved-builds";

/** ?compare=id1,id2 -> ids (deduped, at most 3). */
function parseCompare(v: string | null): string[] {
  if (!v) return [];
  return [...new Set(v.split(",").map((s) => s.trim()).filter(Boolean))].slice(0, MAX_COMPARE);
}

export default function SavedBuildsClient({ fallback }: { fallback: ReactNode }) {
  const hydrated = useHydrated();
  const available = useSavedBuildsAvailable();
  const builds = useSavedBuilds();
  const params = useSearchParams();
  const pathname = usePathname() ?? "/saved";

  const compareParam = params.get("compare");
  const compareIds = parseCompare(compareParam);
  const compareBuilds = compareIds.flatMap((id) => builds.filter((b) => b.id === id));
  const showCompare = compareBuilds.length >= 2;
  // today's prices (sequential, max 6 without a click, cached 10 min)
  const reprice = useReprice(builds, hydrated && available);
  const compareColumns: CompareColumn[] = compareBuilds.map((b) => ({ kind: "build", build: b }));
  const compareToday = compareBuilds.map((b) => todayColumn(b, reprice.results[b.id]));
  const shareHref = showCompare ? savedCompareHref(compareBuilds) : null;
  const [linkStatus, setLinkStatus] = useState<"idle" | "copied" | "failed">("idle");
  const copyCompareLink = (): void => {
    if (!shareHref) return;
    void copyText(new URL(shareHref, window.location.origin).href).then((ok) => {
      setLinkStatus(ok ? "copied" : "failed");
      window.setTimeout(() => setLinkStatus("idle"), ok ? 2000 : 5000);
    });
  };

  // checkbox selection; null = follow the URL (shared ?compare= link)
  const [picked, setPicked] = useState<string[] | null>(null);
  const selected = (picked ?? compareIds).filter((id) => builds.some((b) => b.id === id));
  const [announce, setAnnounce] = useState("");

  const tableRef = useRef<HTMLElement>(null);
  const scrollToTable = useRef(false);
  useEffect(() => {
    if (!scrollToTable.current || !showCompare) return;
    scrollToTable.current = false;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    tableRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    tableRef.current?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
  }, [compareParam, showCompare]);

  // native history API: Next syncs useSearchParams without a server round trip
  const goCompare = (ids: string[], mode: "push" | "replace" = "push"): void => {
    const href = ids.length >= 2 ? `${pathname}?compare=${ids.map(encodeURIComponent).join(",")}` : pathname;
    if (mode === "push") window.history.pushState(null, "", href);
    else window.history.replaceState(null, "", href);
  };

  const toggle = (id: string): void => {
    const cur = selected;
    if (cur.includes(id)) setPicked(cur.filter((x) => x !== id));
    else if (cur.length < MAX_COMPARE) setPicked([...cur, id]);
  };

  const remove = (id: string): void => {
    if (!deleteSavedBuild(id)) return;
    setAnnounce(faSaved.announceRemoved);
    setPicked(selected.filter((x) => x !== id));
    if (compareIds.includes(id)) goCompare(compareIds.filter((x) => x !== id), "replace");
  };

  const live = (
    <p role="status" aria-live="polite" className="sr-only">
      {announce}
    </p>
  );

  if (!hydrated) return <>{fallback}</>;

  if (!available) {
    return (
      <Card>
        <p className="text-sm text-ink">{faSaved.unavailable}</p>
      </Card>
    );
  }

  if (builds.length === 0) {
    return (
      <>
        {live}
        <Card large className="flex flex-col items-start gap-3">
          <h2 className="text-base font-bold text-ink">{faSaved.emptyTitle}</h2>
          <p className="text-sm text-muted leading-7">{faSaved.emptyBody}</p>
          <Button variant="primary" href="/">
            {faSaved.emptyCta}
          </Button>
        </Card>
      </>
    );
  }

  const canCompare = selected.length >= 2 && selected.length <= MAX_COMPARE;
  const showCheck = reprice.remaining > 0;
  const missing = compareIds.length > compareBuilds.length;

  return (
    <div className="flex flex-col gap-4">
      {live}

      {showCheck && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-surface rounded-lg px-4 py-3">
          <p className="text-sm text-muted">{faSaved.today.checkHint}</p>
          <Button variant="neutral" disabled={reprice.loading} onClick={reprice.checkAll}>
            {reprice.loading ? faSaved.today.checking : faSaved.today.check}
          </Button>
        </div>
      )}

      {builds.length >= 2 && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-surface rounded-lg px-4 py-3">
          <p className="text-sm text-muted">
            {selected.length >= MAX_COMPARE ? faSaved.compareMax : faSaved.compareHint}
          </p>
          <Button
            variant="primary"
            disabled={!canCompare}
            onClick={() => {
              scrollToTable.current = true;
              goCompare(selected);
            }}
          >
            {faSaved.compareButton(toFaDigits(selected.length))}
          </Button>
        </div>
      )}

      {missing && compareIds.length > 0 && <p className="text-sm text-warn-ink">{faSaved.compareMissing}</p>}

      {showCompare && (
        <section ref={tableRef} className="scroll-mt-4">
          <CompareTable
            columns={compareColumns}
            today={compareToday}
            actions={
              shareHref && (
                <span className="flex flex-wrap items-center gap-2">
                  <Button variant="neutral" onClick={copyCompareLink}>
                    {faSaved.shareCompare}
                  </Button>
                  <span role="status" className={`text-[13px] font-bold ${linkStatus === "failed" ? "text-danger-ink" : "text-ok-ink"}`}>
                    {linkStatus === "copied" ? faSaved.shareCompareCopied : linkStatus === "failed" ? faBuild.copyFailed : ""}
                  </span>
                </span>
              )
            }
            onClose={() => {
              setPicked(null);
              goCompare([]);
            }}
          />
        </section>
      )}

      <ul className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {builds.map((b) => (
          <li key={b.id} className="min-w-0">
            <SavedBuildCard
              build={b}
              selected={selected.includes(b.id)}
              selectDisabled={!selected.includes(b.id) && selected.length >= MAX_COMPARE}
              showCompare={builds.length >= 2}
              onToggleCompare={() => toggle(b.id)}
              onRemove={() => remove(b.id)}
              today={reprice.results[b.id]}
              todayState={reprice.states[b.id]}
            />
          </li>
        ))}
      </ul>

      <p className="text-[13px] text-muted leading-6">{faSaved.priceNote}</p>
    </div>
  );
}
