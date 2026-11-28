import { Suspense } from "react";
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import SectionTitle from "@/components/ui/SectionTitle";
import HomeClient from "@/components/build/HomeClient";
import HomeHero from "@/components/build/HomeHero";
import HomeSample, { SampleFreshness } from "@/components/build/HomeSample";
import { getMeta } from "@/lib/api";
import { parseHomeQuery } from "@/lib/build-query";
import { faHome } from "@/lib/fa/home";
import { toFaDigits } from "@/lib/format";
import type { MetaApp, MetaGame, MetaTier } from "@/lib/view-types";

export const dynamic = "force-dynamic";

type SP = Record<string, string | string[] | undefined>;

async function loadMeta(): Promise<{ games: MetaGame[]; tiers: MetaTier[]; apps: MetaApp[] } | null> {
  try {
    const data = await getMeta(); // shared, cached 5 min
    return {
      games: data.games.map((g) => ({ id: g.id, nameFa: g.nameFa, popularIr: g.popularIr, tier: g.tier })),
      tiers: (data.gameTiers ?? []).map((t) => ({ id: t.id, nameFa: t.nameFa, descFa: t.descFa })),
      apps: (data.apps ?? []).map((a) => ({ id: a.id, nameFa: a.nameFa, examplesFa: a.examplesFa })),
    };
  } catch {
    return null; // backend is down -> the form shows faCommon.error instead of game chips
  }
}

// Server component: reads the URL and loads the game list on the server, so the
// form is correct in the very first HTML (no flash of default values).
export default async function Home({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const initialValues = parseHomeQuery(sp);
  const meta = await loadMeta();

  return (
    <Container>
      <HomeHero />

      {/* key: if the URL values change, start the client form fresh with them */}
      <HomeClient
        key={JSON.stringify(initialValues)}
        games={meta?.games ?? null}
        tiers={meta?.tiers ?? null}
        apps={meta?.apps ?? null}
        initialValues={initialValues}
      />

      {/* price freshness (from the sample build): streams in, nothing if the API is down */}
      <Suspense fallback={null}>
        <SampleFreshness />
      </Suspense>

      <div className="mt-10 mb-8">
        <SectionTitle>{faHome.howTitle}</SectionTitle>
        <div className="grid md:grid-cols-3 gap-4">
          {faHome.how.map((item, i) => (
            <Card key={item.title}>
              <div className="flex items-center gap-3 mb-2">
                <span className="w-8 h-8 rounded-full bg-brand-fill text-white font-bold flex items-center justify-center">
                  {toFaDigits(i + 1)}
                </span>
                <p className="text-base font-bold text-ink">{item.title}</p>
              </div>
              <p className="text-sm text-muted leading-6">{item.body}</p>
            </Card>
          ))}
        </div>
      </div>

      <Suspense fallback={null}>
        <HomeSample />
      </Suspense>
    </Container>
  );
}
