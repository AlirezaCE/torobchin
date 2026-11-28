import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import OffersTable from "@/components/parts/OffersTable";
import ProductImage from "@/components/parts/ProductImage";
import PriceHistoryChartLazy from "./PriceHistoryChartLazy";
import SpecsTable from "@/components/parts/SpecsTable";
import GameFpsTable from "@/components/parts/GameFpsTable";
import { ApiError, fetchJson } from "@/lib/api";
import type { PartDetail } from "@/lib/view-types";
import { fa } from "@/lib/fa";
import { formatToman, toFaDigits } from "@/lib/format";
import { absoluteUrl } from "@/lib/site";

export const dynamic = "force-dynamic";

type Params = { id: string };

// cache(): generateMetadata and the page share ONE backend call per request.
// Only a backend 404 means "no such part"; other errors go to error.tsx.
const getPartDetail = cache(async (id: string): Promise<PartDetail | null> => {
  try {
    return await fetchJson<PartDetail>(`/api/parts/${encodeURIComponent(id)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
});

const partPath = (id: string): string => `/part/${encodeURIComponent(id)}`;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { id } = await params;
  const detail = await getPartDetail(id);
  if (!detail) return { title: fa.errors.notFoundTitle };
  const { product, offers } = detail;
  const inStock = offers.filter((o) => o.inStock);
  const low = inStock.length ? Math.min(...inStock.map((o) => o.priceToman)) : null;
  const description = fa.part.metaDescription(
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
    category: fa.categories[product.category] ?? product.category,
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
  const cheapest = offers.find((o) => o.inStock) ?? null;

  return (
    <Container>
      <Breadcrumbs
        items={[
          { label: fa.brand, href: "/" },
          { label: fa.parts.crumb, href: "/parts/gpu" },
          { label: fa.categories[product.category] ?? product.category, href: `/parts/${product.category}` },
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
            <ProductImage src={product.imageUrl} alt={product.name} category={product.category} size="lg" />
          </div>
          <div className="min-w-0 flex flex-col gap-4">
            <h1 className="text-xl font-bold text-ink leading-8" dir="auto">{product.name}</h1>
            {buildBadgeTexts(product).length > 0 && (
              <div className="flex flex-wrap gap-2">
                {buildBadgeTexts(product).map((b) => (
                  <Badge key={b}>{b}</Badge>
                ))}
              </div>
            )}
            {cheapest && (
              <div className="bg-hover rounded-lg p-4 flex flex-col gap-3 w-full">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="cheapest">{fa.part.cheapest}</Badge>
                  <span className="text-xl font-bold text-ink">{formatToman(cheapest.priceToman)}</span>
                </div>
                <p className="text-xs text-muted">{fa.parts.inShops(toFaDigits(offers.filter((o) => o.inStock).length))}</p>
                <Button variant="primary" href={cheapest.url} external fullWidth>
                  {fa.part.buyFrom(cheapest.shopName)}
                </Button>
              </div>
            )}
          </div>
        </div>
      </Card>

      <Card className="mt-6">
        <SectionTitle>
          {fa.part.sellers} ({toFaDigits(offers.length)})
        </SectionTitle>
        <OffersTable rows={offers} />
      </Card>

      <Card className="mt-6">
        <SectionTitle>{fa.part.history}</SectionTitle>
        {history.length < 2 ? (
          <p className="text-sm text-muted">{fa.part.noHistory}</p>
        ) : (
          <PriceHistoryChartLazy points={history} />
        )}
      </Card>

      <Card className="mt-6">
        <SectionTitle>{fa.part.specs}</SectionTitle>
        <SpecsTable rows={specs} />
      </Card>

      {gameFps && (
        <Card className="mt-6 mb-8">
          <SectionTitle>{fa.part.fpsTitle}</SectionTitle>
          <GameFpsTable
            rows={gameFps}
            caption={product.category === "cpu" ? fa.part.cpuFpsCaption : fa.part.fpsCaption}
          />
        </Card>
      )}
    </Container>
  );
}

function buildBadgeTexts(p: PartDetail["product"]): string[] {
  switch (p.category) {
    case "gpu":
      return [
        p.gpuChip ? `حافظه ${toFaDigits(p.gpuChip.vramGb)} گیگ` : "",
        p.gpuChip ? `${toFaDigits(p.gpuChip.boardPowerW)} وات` : "",
        p.lengthMm !== null ? `طول ${toFaDigits(p.lengthMm)} میلی‌متر` : "",
      ].filter(Boolean);
    case "cpu":
      return [p.cpuModel?.socket ?? "", p.packaging ? fa.part.spec[p.packaging] : ""].filter(Boolean);
    case "motherboard":
      return [p.chipset ?? "", p.memoryType ?? "", p.formFactor ?? ""].filter(Boolean);
    case "ram":
      return [p.memoryType ?? "", p.capacityGb !== null ? `${toFaDigits(p.capacityGb)} گیگ` : ""].filter(Boolean);
    case "psu":
      return [p.watt !== null ? `${toFaDigits(p.watt)} وات` : "", p.rating ?? ""].filter(Boolean);
    case "ssd":
      return [p.interface ?? "", p.capacityGb !== null ? `${toFaDigits(p.capacityGb)} گیگ` : ""].filter(Boolean);
    case "case":
      return [p.maxGpuLengthMm !== null ? `کارت تا ${toFaDigits(p.maxGpuLengthMm)} میلی‌متر` : ""].filter(Boolean);
    case "cooler":
      return [p.heightMm !== null ? `ارتفاع ${toFaDigits(p.heightMm)} میلی‌متر` : ""].filter(Boolean);
    default:
      return [];
  }
}
