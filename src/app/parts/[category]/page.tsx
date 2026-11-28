import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Button from "@/components/ui/Button";
import PartsListing from "@/components/parts/FilterSidebar";
import ProductCard from "@/components/parts/ProductCard";
import { SHARED_REVALIDATE_S, fetchJson } from "@/lib/api";
import type { FilterOptions, PartsResult } from "@/lib/view-types";
import { fa } from "@/lib/fa";
import { toFaDigits } from "@/lib/format";
import { CATEGORY_VALUES } from "@/lib/view-types";

export const dynamic = "force-dynamic";

type SP = Record<string, string | string[] | undefined>;

// URL params passed through to GET /api/parts (q = product-name search, C2)
const FILTER_KEYS = ["q", "min", "max", "brand", "chip", "socket", "memoryType", "formFactor", "vram", "capacity", "watt", "sort"];

const isCategory = (c: string): boolean => CATEGORY_VALUES.includes(c as (typeof CATEGORY_VALUES)[number]);

export async function generateMetadata({ params }: { params: Promise<{ category: string }> }): Promise<Metadata> {
  const { category } = await params;
  if (!isCategory(category)) return {};
  const name = fa.categories[category] ?? category;
  const title = fa.parts.metaTitle(name);
  const description = fa.parts.metaDescription(name);
  return {
    title,
    description,
    // filters, sort and pages all point at the bare category list
    alternates: { canonical: `/parts/${category}` },
    openGraph: { title, description, url: `/parts/${category}` },
  };
}

export default async function PartsPage({
  params,
  searchParams,
}: {
  params: Promise<{ category: string }>;
  searchParams: Promise<SP>;
}) {
  const { category } = await params;
  if (!isCategory(category)) notFound();
  const sp = await searchParams;
  // Build the querystring exactly as parsePartsQuery saw it: first value if
  // array, skip empty strings.
  const flat = (k: string): string | undefined => {
    const v = sp[k];
    const s = Array.isArray(v) ? v[0] : v;
    return s === "" || s === undefined ? undefined : s;
  };
  const qs = new URLSearchParams({ category });
  for (const k of [...FILTER_KEYS, "page"]) {
    const v = flat(k);
    if (v) qs.set(k, v);
  }
  const [result, options] = await Promise.all([
    // shared lists (not user-specific): cached for 5 minutes
    fetchJson<PartsResult>(`/api/parts?${qs.toString()}`, { revalidate: SHARED_REVALIDATE_S }),
    fetchJson<FilterOptions>(`/api/filters?category=${category}`, { revalidate: SHARED_REVALIDATE_S }),
  ]);

  const pageHref = (p: number): string => {
    const q = new URLSearchParams();
    for (const k of FILTER_KEYS) {
      const v = flat(k);
      if (v) q.set(k, v);
    }
    if (p > 1) q.set("page", String(p));
    const qs = q.toString();
    return `/parts/${category}${qs ? `?${qs}` : ""}`;
  };

  // the «قدرت نسبی» bars are scaled to the strongest item of THIS list
  const perfs = result.items.map((p) => p.perfIndex).filter((v): v is number => v !== null);
  const maxPerf = perfs.length > 0 ? Math.max(...perfs) : null;

  return (
    <Container>
      <Breadcrumbs
        items={[
          { label: fa.brand, href: "/" },
          { label: fa.parts.crumb, href: "/parts/gpu" },
          { label: fa.categories[category] ?? category },
        ]}
      />
      <div className="flex items-baseline gap-3">
        <h1 className="text-xl font-bold text-ink">{fa.parts.listTitle(fa.categories[category] ?? category)}</h1>
        <span className="text-[13px] text-muted">{fa.parts.count(toFaDigits(result.total))}</span>
      </div>

      <div className="flex flex-wrap gap-2 mt-4">
        {CATEGORY_VALUES.map((cat) => (
          <Link
            key={cat}
            href={`/parts/${cat}`}
            className={`inline-flex items-center min-h-[30px] px-[10px] py-[3px] rounded-2xl border text-[13px] font-bold ${
              cat === category ? "bg-select border-select text-on-select" : "border-line bg-surface text-ink hover:border-muted"
            }`}
          >
            {fa.categories[cat]}
          </Link>
        ))}
      </div>

      <PartsListing category={category} options={options} sort={flat("sort") ?? ""}>
        {result.items.length === 0 ? (
          <div className="bg-surface rounded-lg p-6 text-sm text-muted">{fa.parts.empty}</div>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            {result.items.map((p) => (
              <ProductCard key={p.id} product={p} maxPerf={maxPerf} />
            ))}
          </div>
        )}
        {result.pages > 1 && (
          <div className="flex items-center justify-between mt-6">
            {result.page > 1 ? (
              <Button variant="neutral" href={pageHref(result.page - 1)}>{fa.parts.prev}</Button>
            ) : (
              <Button variant="neutral" disabled>{fa.parts.prev}</Button>
            )}
            <span className="text-[13px] text-muted">
              {fa.parts.page(toFaDigits(result.page), toFaDigits(result.pages))}
            </span>
            {result.page < result.pages ? (
              <Button variant="neutral" href={pageHref(result.page + 1)}>{fa.parts.next}</Button>
            ) : (
              <Button variant="neutral" disabled>{fa.parts.next}</Button>
            )}
          </div>
        )}
      </PartsListing>
      <div className="h-8" />
    </Container>
  );
}
