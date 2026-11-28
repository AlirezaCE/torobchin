"use client";

import { useEffect, useId, useRef, useState, useTransition, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { X } from "lucide-react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Skeleton from "@/components/ui/Skeleton";
import Spinner from "@/components/ui/Spinner";
import { ClientApiError, fetchAlternatives } from "@/lib/api-client";
import { buildHref, type FormValues } from "@/lib/build-query";
import { markFocusResults } from "@/lib/focus-results";
import { invalidMessage } from "@/lib/invalid-reason";
import { faBuild } from "@/lib/fa/build";
import { faCategories } from "@/lib/fa/common";
import { faSwap } from "@/lib/fa/swap";
import { formatDeltaToman, formatSignedFa, formatToman, toFaDigits } from "@/lib/format";
import type {
  AlternativesResponse,
  BuildPartsMap,
  BuildRequest,
  Category,
  InvalidReason,
  SwapAlternative,
  SwapCategory,
  SwapChange,
} from "@/lib/view-types";

type Sort = "value" | "cheapest";
type Result =
  | { attempt: number; ok: true; data: AlternativesResponse }
  | { attempt: number; ok: false; status: number | null; reason: InvalidReason | null; part: Category | null };

/** cpu / gpu come best-value first from the API; «ارزان‌ترین» re-sorts by
 *  the change of the build total (other categories already come cheapest first). */
function sortAlternatives(items: SwapAlternative[], sort: Sort): SwapAlternative[] {
  if (sort === "value") return items;
  return [...items].sort((a, b) => a.priceDeltaToman - b.priceDeltaToman);
}

function itemName(item: SwapAlternative): string {
  const t = item.offerTitle?.trim();
  return t ? t : item.name;
}

function changeText(c: SwapChange): string {
  const cat = faCategories[c.category] ?? c.category;
  return c.toName ? faSwap.change(cat, c.toName) : faSwap.changeRemoved(cat);
}

/** Lines under a row: fps per game (cpu/gpu), score per app, or the total score. */
function Deltas({ item, scoreKind }: { item: SwapAlternative; scoreKind: AlternativesResponse["scoreKind"] }) {
  const games = item.perGame ?? [];
  const apps = item.perApp ?? [];
  const tone = (d: number): string => (d > 0 ? "text-ok-ink" : d < 0 ? "text-danger-ink" : "text-muted");
  if (games.length === 0 && apps.length === 0) {
    // daily mode CPU: only the build score moves
    if (scoreKind !== "daily" || item.scoreDelta === 0) return null;
    return (
      <p className={`text-[13px] ${tone(item.scoreDelta)}`}>{faSwap.score(formatSignedFa(item.scoreDelta, 1))}</p>
    );
  }
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-0.5 text-[13px]">
      {games.map((g) => (
        <li key={g.gameId} className="text-muted">
          {g.nameFa}:{" "}
          <span className={`font-bold ${tone(g.fpsDelta)}`}>
            {g.fpsDelta === 0 ? faSwap.noChange : faSwap.fps(formatSignedFa(g.fpsDelta))}
          </span>
        </li>
      ))}
      {apps.map((a) => (
        <li key={a.appId} className="text-muted">
          {a.nameFa}:{" "}
          <span className={`font-bold ${tone(a.scoreDelta)}`}>
            {a.scoreDelta === 0 ? faSwap.noChange : faSwap.score(formatSignedFa(a.scoreDelta, 1))}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** «تعویض» dialog of one part of a build: lists the parts that fit the rest of
 *  the build and opens the custom build made with the chosen one. A native
 *  modal <dialog>: the page behind is inert, Esc closes, focus returns to the
 *  «تعویض» button (the parent also refocuses it). Phones: a bottom sheet. */
export default function SwapPanel({
  category,
  request,
  parts,
  formValues,
  onClose,
}: {
  category: SwapCategory;
  request: BuildRequest;
  parts: BuildPartsMap;
  formValues: FormValues;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const router = useRouter();
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [sort, setSort] = useState<Sort>("value");
  const [chosen, setChosen] = useState<string | null>(null);
  const [navigating, startNavigation] = useTransition();
  const categoryName = faCategories[category] ?? category;

  // no close() in a cleanup: StrictMode's dev re-run would fire `close` and
  // unmount the panel. Unmounting removes the dialog from the top layer anyway.
  useEffect(() => {
    const d = dialogRef.current;
    if (d && !d.open) d.showModal();
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchAlternatives(request, parts, category, ctrl.signal).then(
      (data) => setResult({ attempt, ok: true, data }),
      (err: unknown) => {
        if (ctrl.signal.aborted) return;
        const api = err instanceof ClientApiError ? err : null;
        setResult({ attempt, ok: false, status: api?.status ?? null, reason: api?.reason ?? null, part: api?.part ?? null });
      },
    );
    return () => ctrl.abort();
  }, [request, parts, category, attempt]);

  const loading = result === null || result.attempt !== attempt;
  const close = (): void => dialogRef.current?.close();

  const choose = (item: SwapAlternative): void => {
    setChosen(item.productId);
    markFocusResults(); // the new results focus their heading when they render
    startNavigation(() => router.push(buildHref(formValues, item.parts)));
  };

  let body: ReactNode;
  if (loading) {
    body = (
      <div aria-busy="true">
        <p className="sr-only" role="status">{faSwap.loading}</p>
        <ul className="flex flex-col">
          {[0, 1, 2, 3].map((i) => (
            <li key={i} className="py-3 border-b border-divider flex flex-col gap-2">
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="h-3 w-1/2" />
            </li>
          ))}
        </ul>
      </div>
    );
  } else if (!result.ok) {
    // a 400 says what is wrong (reason + part) on newer backends
    const what = result.status === 400 ? invalidMessage(result.reason, result.part) : null;
    const msg =
      result.status === 429
        ? faSwap.rateLimited
        : result.status === 400
          ? what
            ? `${what}؛ ${faSwap.reasons.refresh}.`
            : faSwap.invalid
          : faSwap.error;
    body = (
      <div role="alert" className="flex flex-col items-start gap-3 py-4">
        <p className="text-sm text-ink">{msg}</p>
        <Button variant="neutral" onClick={() => setAttempt((a) => a + 1)}>
          {faSwap.retry}
        </Button>
      </div>
    );
  } else {
    const { data } = result;
    const perf = data.category === "cpu" || data.category === "gpu";
    const items = sortAlternatives(data.items, perf ? sort : "value");
    const excluded = Object.entries(data.excluded).filter(([, n]) => n > 0);
    body = (
      <>
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <p className="text-[13px] text-muted">{faSwap.count(toFaDigits(data.items.length))}</p>
          {perf && data.items.length > 1 && (
            <div role="group" aria-label={faSwap.sortLabel} className="flex gap-2">
              <Button variant="neutral" pressed={sort === "value"} onClick={() => setSort("value")}>
                {faSwap.sortValue}
              </Button>
              <Button variant="neutral" pressed={sort === "cheapest"} onClick={() => setSort("cheapest")}>
                {faSwap.sortCheapest}
              </Button>
            </div>
          )}
        </div>
        {items.length === 0 ? (
          <p className="text-sm text-muted py-4">{faSwap.empty}</p>
        ) : (
          <ul className="flex flex-col border-t border-divider">
            {items.map((item) => {
              const name = itemName(item);
              const delta = formatDeltaToman(item.priceDeltaToman);
              return (
                <li
                  key={item.productId}
                  className="py-2.5 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 border-b border-divider"
                >
                  <div className="min-w-0 flex flex-col gap-0.5">
                    <p className="truncate text-sm text-ink" title={name}>
                      <span dir="auto">{name}</span>
                    </p>
                    <p className="text-[13px] text-muted">
                      {formatToman(item.priceToman)}
                      {item.isEstimated && (
                        <>
                          {" "}
                          <Badge variant="estimated">{faBuild.estimatedPrice}</Badge>
                        </>
                      )}
                      {" • "}
                      {faSwap.total}:{" "}
                      <span
                        className={`font-bold ${
                          item.priceDeltaToman > 0 ? "text-ink" : item.priceDeltaToman < 0 ? "text-ok-ink" : "text-muted"
                        }`}
                      >
                        {delta ? faSwap.deltaToman(delta) : faSwap.samePrice}
                      </span>
                    </p>
                    <Deltas item={item} scoreKind={data.scoreKind} />
                    {item.changes.map((c) => (
                      <p key={c.category} className="text-[13px] text-warn-ink">
                        {changeText(c)}
                      </p>
                    ))}
                  </div>
                  <div className="flex items-center gap-2">
                    {navigating && chosen === item.productId && <Spinner bare />}
                    <Button
                      variant="outline"
                      disabled={navigating}
                      ariaLabel={faSwap.chooseAria(name)}
                      onClick={() => choose(item)}
                    >
                      {faSwap.choose}
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {excluded.length > 0 && (
          <div className="pt-3 text-[13px] text-muted">
            <p className="font-bold">{faSwap.excludedTitle}</p>
            <ul className="list-disc ps-5">
              {excluded.map(([reason, n]) => (
                <li key={reason}>{(faSwap.excluded[reason] ?? faSwap.excludedOther)(toFaDigits(n))}</li>
              ))}
            </ul>
          </div>
        )}
        {navigating && (
          <p role="status" className="sr-only">
            {faSwap.navigating}
          </p>
        )}
      </>
    );
  }

  const current = result?.ok ? result.data.current : null;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={onClose}
      onClick={(e) => {
        // a click on the backdrop (the dialog box itself, outside the panel) closes
        if (e.target === e.currentTarget) close();
      }}
      className="fixed inset-x-0 bottom-0 top-auto m-0 w-full max-w-none max-h-[85dvh] rounded-t-2xl md:inset-0 md:m-auto md:max-w-xl md:max-h-[80dvh] md:rounded-2xl bg-surface text-ink p-0 overflow-hidden backdrop:bg-black/40"
    >
      <div className="flex flex-col max-h-[inherit]">
        <div className="flex items-center justify-between gap-3 px-4 py-3 border-b border-divider">
          <h2 id={titleId} className="text-base font-bold text-ink">
            {faSwap.title(categoryName)}
          </h2>
          <button
            type="button"
            onClick={close}
            aria-label={faSwap.close}
            className="w-8 h-8 pointer-coarse:w-11 pointer-coarse:h-11 inline-flex items-center justify-center rounded text-muted hover:bg-hover hover:text-ink"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <div className="px-4 py-3 overflow-y-auto overscroll-contain">
          {current && (
            <p className="text-[13px] text-muted pb-2 truncate">
              {faSwap.current}: <span dir="auto" className="text-ink">{current.name}</span>
              {" • "}
              {formatToman(current.priceToman)}
            </p>
          )}
          {body}
        </div>
      </div>
    </dialog>
  );
}
