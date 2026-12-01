import type { Metadata } from "next";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import { ChevronLeft } from "lucide-react";
import { SHARED_REVALIDATE_S, fetchJson } from "@/lib/api";
import { faAbout } from "@/lib/fa/about";
import { faBrand, faCategories, faFooter, faNav } from "@/lib/fa/common";
import { relativeTimeFa, toFaDigits } from "@/lib/format";

// Shared, non-user-specific numbers: the fetch below is served from the Next
// data cache (5 min) and never forwards the client IP. force-dynamic only keeps
// `next build` from prerendering the page against a backend that may be down.
export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: faAbout.title };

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
    workloads?: { mape: number; n: number; date: string };
  };
};

export default async function AboutPage() {
  const data = await fetchJson<AboutData>("/api/about", { revalidate: SHARED_REVALIDATE_S, forwardIp: false });
  const { shops, offers, matched, needsReview, productsByCategory, evalResults } = data;

  const matchedPct = offers > 0 ? Math.round((matched / offers) * 100) : 0;
  const lastCrawl = data.lastCrawl ? new Date(data.lastCrawl) : null;

  return (
    <Container>
      <Breadcrumbs items={[{ label: faBrand, href: "/" }, { label: faNav.about }]} />
      <h1 className="text-xl font-bold text-ink mb-4">{faAbout.title}</h1>

      <div className="flex flex-col gap-4">
        <Card large>
          <SectionTitle>{faAbout.whatTitle}</SectionTitle>
          <p className="text-sm text-ink leading-6">{faAbout.what}</p>
        </Card>

        <Card large>
          <SectionTitle>{faAbout.howTitle}</SectionTitle>
          <div className="flex flex-wrap items-stretch gap-2">
            {faAbout.steps.map((step, i) => (
              <div key={step.title} className="flex items-center gap-2">
                <div className="bg-hover rounded-lg p-3 min-w-[150px]">
                  <p className="text-sm font-bold text-ink">
                    {toFaDigits(i + 1)}. {step.title}
                  </p>
                  <p className="text-[13px] text-muted mt-1 leading-5">{step.body}</p>
                </div>
                {i < faAbout.steps.length - 1 && (
                  <ChevronLeft size={16} className="text-muted hidden md:block" />
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card large>
          <SectionTitle>{faAbout.statsTitle}</SectionTitle>
          <ul className="text-sm text-ink leading-7">
            <li>{toFaDigits(shops)} {faAbout.stats.shops}</li>
            <li>{toFaDigits(offers)} {faAbout.stats.offers}</li>
            <li>{toFaDigits(matchedPct)}٪ {faAbout.stats.matched}</li>
            <li>{toFaDigits(needsReview)} {faAbout.stats.review}</li>
            {lastCrawl && <li>{faAbout.stats.lastCrawl}: {relativeTimeFa(lastCrawl)}</li>}
            {productsByCategory
              .slice()
              .sort((a, b) => a.category.localeCompare(b.category))
              .map((row) => (
                <li key={row.category}>
                  {faCategories[row.category] ?? row.category}: {toFaDigits(row.count)}
                </li>
              ))}
          </ul>
        </Card>

        <Card large>
          <SectionTitle>{faAbout.fpsTitle}</SectionTitle>
          <pre className="bg-hover rounded-lg p-4 text-[13px] text-ink leading-6 overflow-x-auto" dir="ltr">
{`gpuFps = gpuRefFps[res] * perfIndex / 100   (× 0.8 if vramGb < vramNeedGb[res])
cpuFps = cpuRefFps[res] * gamingIndex / 100
fps   = min(gpuFps, cpuFps)   // the lower one is the bottleneck`}
          </pre>
          <p className="text-sm text-ink leading-6 mt-3">{faAbout.fpsModel}</p>
        </Card>

        <Card large>
          <SectionTitle>{faAbout.accuracyTitle}</SectionTitle>
          <ul className="text-sm text-ink leading-7">
            <li>
              {evalResults.matching
                ? faAbout.matchingAcc(toFaDigits(evalResults.matching.accuracy), toFaDigits(evalResults.matching.n))
                : faAbout.notMeasured}
              {evalResults.matching ? ` (${toFaDigits(evalResults.matching.date)})` : ""}
            </li>
            <li>
              {evalResults.fps
                ? faAbout.fpsErr(toFaDigits(evalResults.fps.mape), toFaDigits(evalResults.fps.n))
                : faAbout.notMeasured}
              {evalResults.fps ? ` (${toFaDigits(evalResults.fps.date)})` : ""}
            </li>
            {evalResults.workloads && (
              <li>
                {faAbout.workloadErr(toFaDigits(evalResults.workloads.mape), toFaDigits(evalResults.workloads.n))}
                {` (${toFaDigits(evalResults.workloads.date)})`}
              </li>
            )}
          </ul>
          {evalResults.workloads && <p className="text-[13px] text-muted leading-6 mt-2">{faAbout.workloadNote}</p>}
        </Card>

        <Card large>
          <SectionTitle>{faAbout.decisionsTitle}</SectionTitle>
          <ul className="list-disc ps-5 text-sm text-ink leading-7">
            {faAbout.decisions.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </Card>

        <Card large className="mb-8">
          <SectionTitle>{faAbout.independenceTitle}</SectionTitle>
          <p className="text-sm text-ink leading-6">{faFooter.disclaimer}</p>
        </Card>
      </div>
    </Container>
  );
}
