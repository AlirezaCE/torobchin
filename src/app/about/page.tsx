import type { Metadata } from "next";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import { ChevronLeft } from "lucide-react";
import { fetchJson } from "@/lib/api";
import { fa } from "@/lib/fa";
import { relativeTimeFa, toFaDigits } from "@/lib/format";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: fa.about.title };

type AboutData = {
  shops: number;
  offers: number;
  matched: number;
  needsReview: number;
  lastCrawl: string | null;
  productsByCategory: { category: string; count: number }[];
  evalResults: {
    matching?: { accuracy: number; n: number; date: string; method?: string };
    fps?: { mape: number; n: number; date: string };
  };
};

export default async function AboutPage() {
  const data = await fetchJson<AboutData>("/api/about");
  const { shops, offers, matched, needsReview, productsByCategory, evalResults } = data;

  const matchedPct = offers > 0 ? Math.round((matched / offers) * 100) : 0;
  const lastCrawl = data.lastCrawl ? new Date(data.lastCrawl) : null;

  return (
    <Container>
      <Breadcrumbs items={[{ label: fa.brand, href: "/" }, { label: fa.nav.about }]} />
      <h1 className="text-xl font-bold text-ink mb-4">{fa.about.title}</h1>

      <div className="flex flex-col gap-4">
        <Card large>
          <SectionTitle>ترب‌چین چیست؟</SectionTitle>
          <p className="text-sm text-ink leading-6">{fa.about.what}</p>
        </Card>

        <Card large>
          <SectionTitle>چطور کار می‌کند؟</SectionTitle>
          <div className="flex flex-wrap items-stretch gap-2">
            {fa.about.steps.map((step, i) => (
              <div key={step.title} className="flex items-center gap-2">
                <div className="bg-hover rounded-lg p-3 min-w-[150px]">
                  <p className="text-sm font-bold text-ink">
                    {toFaDigits(i + 1)}. {step.title}
                  </p>
                  <p className="text-[13px] text-muted mt-1 leading-5">{step.body}</p>
                </div>
                {i < fa.about.steps.length - 1 && (
                  <ChevronLeft size={16} className="text-muted hidden md:block" />
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card large>
          <SectionTitle>{fa.about.statsTitle}</SectionTitle>
          <ul className="text-sm text-ink leading-7">
            <li>{toFaDigits(shops)} {fa.about.stats.shops}</li>
            <li>{toFaDigits(offers)} {fa.about.stats.offers}</li>
            <li>{toFaDigits(matchedPct)}٪ {fa.about.stats.matched}</li>
            <li>{toFaDigits(needsReview)} {fa.about.stats.review}</li>
            {lastCrawl && <li>{fa.about.stats.lastCrawl}: {relativeTimeFa(lastCrawl)}</li>}
            {productsByCategory
              .slice()
              .sort((a, b) => a.category.localeCompare(b.category))
              .map((row) => (
                <li key={row.category}>
                  {fa.categories[row.category] ?? row.category}: {toFaDigits(row.count)}
                </li>
              ))}
          </ul>
        </Card>

        <Card large>
          <SectionTitle>{fa.about.fpsTitle}</SectionTitle>
          <pre className="bg-hover rounded-lg p-4 text-[13px] text-ink leading-6 overflow-x-auto" dir="ltr">
{`gpuFps = gpuRefFps[res] * perfIndex / 100   (× 0.8 if vramGb < vramNeedGb[res])
cpuFps = cpuRefFps[res] * gamingIndex / 100
fps   = min(gpuFps, cpuFps)   // the lower one is the bottleneck`}
          </pre>
          <p className="text-sm text-ink leading-6 mt-3">{fa.about.fpsModel}</p>
        </Card>

        <Card large>
          <SectionTitle>{fa.about.accuracyTitle}</SectionTitle>
          <ul className="text-sm text-ink leading-7">
            <li>
              {evalResults.matching
                ? fa.about.matchingAcc(toFaDigits(evalResults.matching.accuracy), toFaDigits(evalResults.matching.n))
                : fa.about.notMeasured}
              {evalResults.matching ? ` (${toFaDigits(evalResults.matching.date)})` : ""}
            </li>
            <li>
              {evalResults.fps
                ? fa.about.fpsErr(toFaDigits(evalResults.fps.mape), toFaDigits(evalResults.fps.n))
                : fa.about.notMeasured}
              {evalResults.fps ? ` (${toFaDigits(evalResults.fps.date)})` : ""}
            </li>
          </ul>
        </Card>

        <Card large>
          <SectionTitle>{fa.about.decisionsTitle}</SectionTitle>
          <ul className="list-disc ps-5 text-sm text-ink leading-7">
            {fa.about.decisions.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </Card>

        <Card large className="mb-8">
          <SectionTitle>{fa.about.independenceTitle}</SectionTitle>
          <p className="text-sm text-ink leading-6">{fa.footer.disclaimer}</p>
        </Card>
      </div>
    </Container>
  );
}
