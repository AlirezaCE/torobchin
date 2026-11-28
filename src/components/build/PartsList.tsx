"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";
import Button from "@/components/ui/Button";
import Badge from "@/components/ui/Badge";
import CategoryIcon from "@/components/ui/CategoryIcon";
import { faBuild } from "@/lib/fa/build";
import { faCategories } from "@/lib/fa/common";
import { faSwap } from "@/lib/fa/swap";
import { formatMillions, formatToman } from "@/lib/format";
import { isSwapCategory } from "@/lib/build-query";
import type { BuildPartRow, SwapCategory } from "@/lib/view-types";

function truncate(s: string, max: number): string {
  return s.length > max ? `${s.slice(0, max)}…` : s;
}

/** The real Torob listing title when the backend sends it (newer API), else the product name. */
function displayName(part: BuildPartRow): string {
  const offerTitle = part.offerTitle;
  return offerTitle && offerTitle.trim() ? offerTitle.trim() : part.name;
}

function remainingText(remaining: number): string {
  return remaining > 0
    ? faBuild.remaining(formatMillions(remaining))
    : remaining < 0
      ? faBuild.over(formatMillions(-remaining))
      : faBuild.remainingNone;
}

/** True while `ref`'s element is (even partly) on screen. */
function useOnScreen(ref: RefObject<Element | null>): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setOn(e.isIntersecting));
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);
  return on;
}

// Parts table. lg+: ONE grid with fixed tracks, so every column lines up on
// every row —
//   [thumb 40] [category 110] [name 1fr] [price 130, end] [swap 84] [buy 64]
// (the swap slot stays empty on rows that cannot be swapped). Below lg: two
// lines per part (category + price / name + actions). When every part comes
// from the same shop it is named once above the list. On phones a bottom bar
// keeps «جمع کل» in view while the list is on screen but its own total is not
// (so it never covers the footer or the end of the page).
export default function PartsList({
  parts,
  totalToman,
  budgetToman,
  onSwap,
}: {
  parts: BuildPartRow[];
  totalToman: number;
  budgetToman: number;
  /** /build only: adds a «تعویض» button to each swappable row */
  onSwap?: (category: SwapCategory) => void;
}) {
  const remaining = budgetToman - totalToman;
  const shops = new Set(parts.map((p) => p.shopName));
  const oneShop = shops.size === 1 ? parts[0]?.shopName : null;
  const listRef = useRef<HTMLUListElement>(null);
  const totalRef = useRef<HTMLDivElement>(null);
  const listOn = useOnScreen(listRef);
  const totalOn = useOnScreen(totalRef);
  return (
    <div>
      {oneShop && <p className="text-[13px] text-muted -mt-2 mb-1">{faBuild.partsSource(oneShop)}</p>}
      <ul ref={listRef} data-testid="parts-list">
        {parts.map((part) => {
          const name = displayName(part);
          const category = faCategories[part.category] ?? part.category;
          const swappable = onSwap && isSwapCategory(part.category);
          const withCpu = onSwap && part.category === "motherboard";
          return (
            <li
              key={part.productId}
              className="py-2.5 grid grid-cols-[minmax(0,1fr)_auto] lg:grid-cols-[40px_110px_minmax(0,1fr)_130px_84px_64px] items-center gap-x-3 gap-y-0.5 border-b border-divider last:border-b-0"
            >
              <div className="hidden lg:block lg:col-start-1 lg:row-start-1">
                <CategoryIcon category={part.category} size="sm" />
              </div>
              <p className="row-start-1 col-start-1 lg:col-start-2 text-[13px] text-muted truncate">
                {category}
                <span className="lg:hidden">
                  {!oneShop && <span> • {part.shopName}</span>}
                  {withCpu && <span> • {faSwap.withCpu}</span>}
                </span>
              </p>
              <div className="row-start-2 col-start-1 lg:row-start-1 lg:col-start-3 min-w-0">
                {/* the block stays RTL; only the name is direction-isolated, so a
                    title starting with Latin letters ("RTX 4060 …") reads right */}
                <Link
                  href={`/part/${part.productId}`}
                  className="block line-clamp-2 lg:line-clamp-1 text-sm text-ink hover:text-brand hover:underline"
                  title={name}
                >
                  <span dir="auto">{name}</span>
                </Link>
                {(!oneShop || withCpu) && (
                  <p className="hidden lg:block text-[13px] leading-5 text-muted truncate">
                    {!oneShop && part.shopName}
                    {!oneShop && withCpu && " • "}
                    {withCpu && faSwap.withCpu}
                  </p>
                )}
                {/* printed page: the buy link as text after the name */}
                <p className="hidden print:block text-[10pt] leading-4 break-all" dir="ltr">
                  {part.url}
                </p>
                {(part.warranty || part.isEstimated || (part.category === "gpu" && part.lengthEstimated)) && (
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 mt-0.5">
                    {part.warranty && <Badge variant="warranty">{truncate(part.warranty, 40)}</Badge>}
                    {part.isEstimated && <Badge variant="estimated">{faBuild.estimatedPrice}</Badge>}
                    {part.category === "gpu" && part.lengthEstimated && (
                      <span className="text-[13px] leading-5 text-muted">{faBuild.lengthEstimated}</span>
                    )}
                  </div>
                )}
              </div>
              <p className="row-start-1 col-start-2 lg:col-start-4 text-sm font-bold text-ink text-end whitespace-nowrap">
                {formatToman(part.priceToman)}
              </p>
              <div className="row-start-2 col-start-2 lg:contents justify-self-end flex items-center gap-1 print:hidden">
                <div className="lg:col-start-5 lg:row-start-1 lg:justify-self-end">
                  {swappable && (
                    <Button
                      variant="ghost"
                      ariaLabel={faSwap.buttonAria(category)}
                      onClick={() => onSwap(part.category as SwapCategory)}
                    >
                      <ArrowLeftRight size={14} aria-hidden="true" />
                      {faSwap.button}
                    </Button>
                  )}
                </div>
                <div className="lg:col-start-6 lg:row-start-1 lg:justify-self-end">
                  <Button variant="solid-sm" href={part.url} external ariaLabel={faBuild.buyAria(name)}>
                    {faBuild.buyShort}
                  </Button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      <div
        ref={totalRef}
        className="mt-1 pt-3 border-t border-line flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5"
      >
        <p className="text-base font-bold text-ink">
          {faBuild.total}: {formatToman(totalToman)}
        </p>
        <p className="text-sm text-muted">{remainingText(remaining)}</p>
      </div>

      {/* phones: the total stays in view while the list is on screen */}
      <div
        aria-hidden="true"
        className={`md:hidden print:hidden fixed inset-x-0 bottom-0 z-30 bg-surface border-t border-line px-4 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] transition-transform ${
          listOn && !totalOn ? "translate-y-0" : "translate-y-full"
        }`}
      >
        <div className="flex items-baseline justify-between gap-3">
          <p className="text-base font-bold text-ink">
            {faBuild.total}: {formatToman(totalToman)}
          </p>
          <p className="text-[13px] text-muted text-end">{remainingText(remaining)}</p>
        </div>
      </div>
    </div>
  );
}
