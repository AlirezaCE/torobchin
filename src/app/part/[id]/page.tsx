import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import RecentPartTracker from "@/components/parts/RecentPartTracker";
import RecentlyViewed from "@/components/parts/RecentlyViewed";
import PriceChangeBadge from "@/components/parts/PriceChangeBadge";
import OffersTable from "@/components/parts/OffersTable";
import ProductImage from "@/components/parts/ProductImage";
import PriceHistoryChart from "@/components/parts/PriceHistoryChart";
import SpecsTable from "@/components/parts/SpecsTable";
import GameFpsTable from "@/components/parts/GameFpsTable";
import { ApiError, SHARED_REVALIDATE_S, fetchJson } from "@/lib/api";
import type { PartDetail } from "@/lib/view-types";
import { faBuild } from "@/lib/fa/build";
import { faBrand, faCategories, faErrors } from "@/lib/fa/common";
import { faPart } from "@/lib/fa/part";
import { faParts } from "@/lib/fa/parts";
import { formatToman, toFaDigits } from "@/lib/format";
import { priceChangeView } from "@/lib/price-change";
import { absoluteUrl } from "@/lib/site";

type Params = { id: string };

// Not force-dynamic: the page never reads searchParams/headers, and the fetch is
// shared data (cached 5 min, no client IP forwarded), so views and crawler hits
// are served from the Next cache. No generateStaticParams: nothing is
// prerendered from API data at build time.
// cache(): generateMetadata and the page share ONE backend call per request.
// Only a backend 404 means "no such part"; other errors go to error.tsx.
const getPartDetail = cache(async (id: string): Promise<PartDetail | null> => {
  try {
    return await fetchJson<PartDetail>(`/api/parts/${encodeURIComponent(id)}`, {
      revalidate: SHARED_REVALIDATE_S,
      forwardIp: false,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
});

const partPath = (id: string): string => `/part/${encodeURIComponent(id)}`;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { id } = await params;
  const detail = await getPartDetail(id);
  if (!detail) return { title: faErrors.notFoundTitle };
  const { product, offers } = detail;
  const inStock = offers.filter((o) => o.inStock);
  const low = inStock.length ? Math.min(...inStock.map((o) => o.priceToman)) : null;
  const description = faPart.metaDescription(
    product.name,
    low !== null ? formatToman(low) : null,
    toFaDigits(inStock.length),
  );
  const images = product.imageUrl ? [{ url: product.imageUrl, alt: product.name }] : undefined;
  return {
    title: product.name,
    description,
    alternates: { canonical: partPath(product.id) },
    openGraph: { title: product.name, description, url: partPath(product.id), ...(images ? { images } : {}) },
    twitter: { title: product.name, description, ...(images ? { images: images.map((i) => i.url) } : {}) },
  };
}

/** schema.org Product + AggregateOffer. Prices are toman; schema.org wants an
 *  ISO currency, so they are given in rial (IRR = toman × 10). */
function productJsonLd(detail: PartDetail): Record<string, unknown> {
  const { product, offers } = detail;
  const inStock = offers.filter((o) => o.inStock);
  const prices = inStock.map((o) => o.priceToman * 10);
  return {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    ...(product.imageUrl ? { image: [product.imageUrl] } : {}),
    ...(product.brand && product.brand.toLowerCase() !== "generic" ? { brand: { "@type": "Brand", name: product.brand } } : {}),
    category: faCategories[product.category] ?? product.category,
    url: absoluteUrl(partPath(product.id)),
    ...(prices.length
      ? {
          offers: {
            "@type": "AggregateOffer",
            priceCurrency: "IRR",
            lowPrice: Math.min(...prices),
            highPrice: Math.max(...prices),
            offerCount: prices.length,
            availability: "https://schema.org/InStock",
          },
        }
      : {}),
  };
}

export default async function PartPage({ params }: { params: Promise<Params> }) {
  const { id } = await params;
  const detail = await getPartDetail(id);
  if (!detail) notFound();
  const { product, offers, history, specs, gameFps } = detail;
  const inStock = offers.filter((o) => o.inStock);
  const cheapest = inStock[0] ?? null;
  // exactly one (available) offer: the hero price box says it all, so the
  // «فروشندگان (۱)» table below would only repeat it
  const single = offers.length === 1 && cheapest !== null;
  const listingTitle = cheapest?.title?.trim() || "";
  const badgeTexts = buildBadgeTexts(product);
  const change = priceChangeView(detail.priceChange);

  return (
    <Container>
      <Breadcrumbs
        items={[
          { label: faBrand, href: "/" },
          { label: faParts.crumb, href: "/parts/gpu" },
          { label: faCategories[product.category] ?? product.category, href: `/parts/${product.category}` },
          { label: product.name },
        ]}
      />

      <script
        type="application/ld+json"
        // escape "<" so product text can never close the script tag
        dangerouslySetInnerHTML={{ __html: JSON.stringify(productJsonLd(detail)).replace(/</g, "\\u003c") }}
      />

      {/* two balanced columns (image | title + specs + price), stacked on phones */}
      <Card large>
        <div className="grid gap-6 md:grid-cols-2 md:items-center">
          <div className="flex items-center justify-center rounded-lg bg-hover/50 p-4 min-h-[240px]">
            <ProductImage src={product.imageUrl} alt={product.name} category={product.category} size="lg" priority />
          </div>
          <div className="min-w-0 flex flex-col gap-4">
            <div>
              {/* <bdi>: a Latin name keeps the block's start alignment (dir="auto"
                  on the heading itself would flip it to the far left) */}
              <h1 className="text-xl md:text-2xl font-bold text-ink leading-9 text-start">
                <bdi>{product.name}</bdi>
              </h1>
              {!single && listingTitle && listingTitle !== product.name && (
                <p className="mt-1 text-sm text-muted leading-6 line-clamp-2 text-start">
                  <bdi>{listingTitle}</bdi>
                </p>
              )}
            </div>
            {badgeTexts.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {badgeTexts.map((b) => (
                  <Badge key={b}>{b}</Badge>
                ))}
              </div>
            )}
            {cheapest && (
              <div className="bg-hover rounded-lg p-4 flex flex-col gap-3 w-full">
                <div className="flex flex-wrap items-center gap-2">
                  {!single && <Badge variant="cheapest">{faPart.cheapest}</Badge>}
                  <span className="text-xl font-bold text-ink">{formatToman(cheapest.priceToman)}</span>
                  {change && <PriceChangeBadge view={change} />}
                </div>
                {single ? (
                  <div className="flex flex-col gap-1">
                    <p className="text-sm font-bold text-ink">{faPart.soldBy(cheapest.shopName, cheapest.shopCity)}</p>
                    {listingTitle && (
                      <p className="text-[13px] leading-5 text-muted line-clamp-2 text-start">
                        <bdi>{listingTitle}</bdi>
                      </p>
                    )}
                    {(cheapest.warranty || cheapest.estimated) && (
                      <span className="inline-flex flex-wrap gap-2 mt-1">
                        {cheapest.warranty && <Badge variant="warranty">{cheapest.warranty}</Badge>}
                        {cheapest.estimated && <Badge variant="estimated">{faBuild.estimatedPrice}</Badge>}
                      </span>
                    )}
                  </div>
                ) : (
                  <p className="text-[13px] text-muted">{faParts.inShops(toFaDigits(inStock.length))}</p>
                )}
                <Button variant="primary" href={cheapest.url} external fullWidth>
                  {faPart.buyFrom(cheapest.shopName)}
                </Button>
              </div>
            )}
          </div>
        </div>
      </Card>

      {!single && (
        <Card className="mt-6">
          <SectionTitle>
            {faPart.sellers} ({toFaDigits(offers.length)})
          </SectionTitle>
          <OffersTable rows={offers} />
        </Card>
      )}

      <Card className="mt-6">
        <SectionTitle>{faPart.history}</SectionTitle>
        <PriceHistoryChart points={history} />
      </Card>

      <Card className="mt-6">
        <SectionTitle>{faPart.specs}</SectionTitle>
        <SpecsTable rows={specs} />
      </Card>

      {gameFps && (
        <Card className="mt-6">
          <SectionTitle>{faPart.fpsTitle}</SectionTitle>
          <GameFpsTable
            rows={gameFps}
            caption={product.category === "cpu" ? faPart.cpuFpsCaption : faPart.fpsCaption}
          />
        </Card>
      )}

      <RecentPartTracker
        part={{
          id: product.id,
          name: product.name,
          category: product.category,
          imageUrl: product.imageUrl,
          priceToman: cheapest?.priceToman ?? null,
        }}
      />
      <RecentlyViewed currentId={product.id} />
      <div className="h-8" />
    </Container>
  );
}

function buildBadgeTexts(p: PartDetail["product"]): string[] {
  const b = faPart.badge;
  switch (p.category) {
    case "gpu":
      return [
        p.gpuChip ? b.vram(toFaDigits(p.gpuChip.vramGb)) : "",
        p.gpuChip ? b.watt(toFaDigits(p.gpuChip.boardPowerW)) : "",
        p.lengthMm !== null ? b.length(toFaDigits(p.lengthMm)) : "",
      ].filter(Boolean);
    case "cpu":
      return [p.cpuModel?.socket ?? "", p.packaging ? faPart.spec[p.packaging] : ""].filter(Boolean);
    case "motherboard":
      return [p.chipset ?? "", p.memoryType ?? "", p.formFactor ?? ""].filter(Boolean);
    case "ram":
      return [p.memoryType ?? "", p.capacityGb !== null ? b.capacity(toFaDigits(p.capacityGb)) : ""].filter(Boolean);
    case "psu":
      return [p.watt !== null ? b.watt(toFaDigits(p.watt)) : "", p.rating ?? ""].filter(Boolean);
    case "ssd":
      return [p.interface ?? "", p.capacityGb !== null ? b.capacity(toFaDigits(p.capacityGb)) : ""].filter(Boolean);
    case "case":
      return [p.maxGpuLengthMm !== null ? b.caseGpu(toFaDigits(p.maxGpuLengthMm)) : ""].filter(Boolean);
    case "cooler":
      return [p.heightMm !== null ? b.height(toFaDigits(p.heightMm)) : ""].filter(Boolean);
    default:
      return [];
  }
}
