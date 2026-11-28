"use client";

import Link from "next/link";
import ProductImage from "./ProductImage";
import SectionTitle from "@/components/ui/SectionTitle";
import { faCategories } from "@/lib/fa/common";
import { faParts } from "@/lib/fa/parts";
import { formatToman } from "@/lib/format";
import { recentExcluding } from "@/lib/recent-parts";
import { useRecentParts } from "@/lib/use-recent-parts";

/** «اخیراً دیده‌ای»: compact cards of the last viewed parts (this browser only).
 *  Hidden while empty — and on the server / during hydration, so the markup
 *  never differs between the two. `currentId` = the part page being viewed. */
export default function RecentlyViewed({ currentId = null }: { currentId?: string | null }) {
  const items = recentExcluding(useRecentParts(), currentId);
  if (items.length === 0) return null;
  return (
    <section aria-labelledby="recent-title" className="mt-8">
      <SectionTitle id="recent-title">{faParts.recentTitle}</SectionTitle>
      <ul className="flex gap-2 overflow-x-auto pb-1 -mx-4 px-4 md:mx-0 md:px-0 md:flex-wrap md:overflow-visible">
        {items.map((p) => (
          <li key={p.id} className="shrink-0 w-[220px] md:w-[calc(25%-6px)]">
            <Link href={`/part/${encodeURIComponent(p.id)}`} className="flex items-center gap-3 bg-surface rounded-lg p-2 h-full">
              <span className="shrink-0">
                <ProductImage src={p.imageUrl} alt="" category={p.category} size="sm" />
              </span>
              <span className="min-w-0 flex flex-col gap-0.5">
                <span className="text-[13px] leading-5 text-muted">{faCategories[p.category] ?? p.category}</span>
                <span className="text-sm text-ink leading-5 line-clamp-2" dir="auto">{p.name}</span>
                {p.priceToman !== null && <span className="text-[13px] font-bold text-ink">{formatToman(p.priceToman)}</span>}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
