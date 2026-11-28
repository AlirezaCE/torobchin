import Link from "next/link";
import Button from "@/components/ui/Button";
import Badge from "@/components/ui/Badge";
import { fa } from "@/lib/fa";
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

// Compact parts table. Desktop: one line per part (category · name · price ·
// buy). Phones: two lines (category + price / name + buy). When every part
// comes from the same shop it is named once above the list, not on each row.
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
  return (
    <div>
      {oneShop && <p className="text-xs text-muted -mt-2 mb-1">{fa.build.partsSource(oneShop)}</p>}
      <ul>
        {parts.map((part) => {
          const name = displayName(part);
          const category = fa.categories[part.category] ?? part.category;
          return (
            <li
              key={part.productId}
              className="-mx-4 px-4 py-2.5 grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[120px_minmax(0,1fr)_auto_auto] items-center gap-x-3 md:gap-x-4 gap-y-0.5 border-b border-divider hover:bg-hover"
            >
              <p className="row-start-1 col-start-1 text-xs text-muted truncate">
                {category}
                {!oneShop && <span> • {part.shopName}</span>}
                {onSwap && part.category === "motherboard" && <span> • {fa.swap.withCpu}</span>}
              </p>
              <div className="row-start-2 col-start-1 md:row-start-1 md:col-start-2 min-w-0">
                {/* the block stays RTL; only the name is direction-isolated, so a
                    title starting with Latin letters ("RTX 4060 …") reads right */}
                <Link
                  href={`/part/${part.productId}`}
                  className="block truncate text-sm text-ink hover:text-brand hover:underline"
                  title={name}
                >
                  <span dir="auto">{name}</span>
                </Link>
                {(part.warranty || part.isEstimated || (part.category === "gpu" && part.lengthEstimated)) && (
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 mt-0.5">
                    {part.warranty && <Badge variant="warranty">{truncate(part.warranty, 40)}</Badge>}
                    {part.isEstimated && <Badge variant="estimated">قیمت تخمینی</Badge>}
                    {part.category === "gpu" && part.lengthEstimated && (
                      <span className="text-[11px] leading-4 text-muted">{fa.build.lengthEstimated}</span>
                    )}
                  </div>
                )}
              </div>
              <p className="row-start-1 col-start-2 md:col-start-3 text-sm font-bold text-ink text-left whitespace-nowrap">
                {formatToman(part.priceToman)}
              </p>
              <div className="row-start-2 col-start-2 md:row-start-1 md:col-start-4 justify-self-end flex items-center gap-2">
                {onSwap && isSwapCategory(part.category) && (
                  <Button
                    variant="outline"
                    ariaLabel={fa.swap.buttonAria(category)}
                    onClick={() => onSwap(part.category as SwapCategory)}
                  >
                    {fa.swap.button}
                  </Button>
                )}
                <Button variant="outline" href={part.url} external ariaLabel={fa.build.buyAria(name)}>
                  {fa.build.buyShort}
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      <p className="pt-3 text-sm text-ink">
        <span className="font-bold">{fa.build.total}: {formatToman(totalToman)}</span>
        <span className="text-muted">
          {" • "}
          {remaining > 0
            ? fa.build.remaining(formatMillions(remaining))
            : remaining < 0
              ? fa.build.over(formatMillions(-remaining))
              : fa.build.remainingNone}
        </span>
      </p>
    </div>
  );
}
