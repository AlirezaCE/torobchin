import Link from "next/link";
import ProductImage from "./ProductImage";
import PriceChangeBadge from "./PriceChangeBadge";
import { faParts } from "@/lib/fa/parts";
import { formatToman, toFaDigits } from "@/lib/format";
import { change30View } from "@/lib/price-change";
import type { ProductCardData } from "@/lib/view-types";

/** `maxPerf` = the strongest perfIndex in the list on screen: the «قدرت نسبی»
 *  bar is scaled to it (the best item of the list fills the bar). */
export default function ProductCard({
  product,
  maxPerf = null,
}: {
  product: ProductCardData;
  maxPerf?: number | null;
}) {
  const power =
    (product.category === "gpu" || product.category === "cpu") &&
    product.perfIndex !== null &&
    maxPerf !== null &&
    maxPerf > 0
      ? Math.max(0, Math.min(100, Math.round((product.perfIndex / maxPerf) * 100)))
      : null;
  const manyShops = product.offerCount >= 2;
  const offerTitle = product.offerTitle?.trim();
  const change = change30View(product.change30Pct);
  return (
    <Link href={`/part/${product.id}`} className="flex flex-col bg-surface rounded-lg p-[5px] pb-3 h-full">
      <ProductImage src={product.imageUrl} alt={product.name} category={product.category} size="md" />
      <div className="mx-auto mt-3 w-full px-[7px] text-sm font-bold text-ink leading-6 line-clamp-2" dir="auto">
        {product.name}
      </div>
      {offerTitle && (
        <p className="px-[7px] text-[13px] leading-5 text-muted truncate" dir="auto" title={offerTitle}>
          {offerTitle}
        </p>
      )}
      {power !== null && (
        <div className="px-[7px] mt-2" title={faParts.relPowerTitle(toFaDigits(100))}>
          <div className="flex items-center justify-between gap-2 text-[13px] leading-5 text-muted">
            <span>{faParts.relPower}</span>
            <span className="">{toFaDigits(power)}٪</span>
          </div>
          <div className="h-1.5 rounded-full bg-subtle overflow-hidden" aria-hidden="true">
            <div className="h-full rounded-full bg-info" style={{ width: `${power}%` }} />
          </div>
        </div>
      )}
      <div className="mt-auto pt-3 px-[7px]">
        <p className="text-sm font-bold text-ink">
          {manyShops && faParts.from}
          {formatToman(product.priceToman)}
        </p>
        {change && (
          <p className="mt-1">
            <PriceChangeBadge view={change} compact />
          </p>
        )}
        {manyShops && (
          <p className="text-[13px] leading-5 text-muted truncate">{faParts.inShops(toFaDigits(product.offerCount))}</p>
        )}
      </div>
    </Link>
  );
}
