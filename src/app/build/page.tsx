import type { Metadata } from "next";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import BuildResultsClient from "@/components/build/BuildResultsClient";
import { ApiError, getMeta, postBuild, postCustomBuild } from "@/lib/api";
import type { BuildRequest, BuildResponse, CustomBuildResponse } from "@/lib/view-types";
import { BuildQuerySchema } from "@/lib/schemas";
import { formatPartsParam } from "@/lib/build-query";
import { faBuild } from "@/lib/fa/build";
import { faBrand } from "@/lib/fa/common";
import { formatMillions } from "@/lib/format";

export const dynamic = "force-dynamic";

type SP = Record<string, string | string[] | undefined>;

export async function generateMetadata({ searchParams }: { searchParams: Promise<SP> }): Promise<Metadata> {
  const sp = await searchParams;
  const parsed = BuildQuerySchema.safeParse(sp);
  return {
    title: parsed.success ? faBuild.pageTitle(formatMillions(parsed.data.budget * 1_000_000)) : faBuild.crumb,
  };
}

function InvalidRequest() {
  return (
    <Container>
      <Breadcrumbs items={[{ label: faBrand, href: "/" }, { label: faBuild.crumb }]} />
      <Card large>
        <p className="text-sm text-ink mb-4">{faBuild.invalid}</p>
        <Button variant="primary" href="/">{faBuild.backHome}</Button>
      </Card>
    </Container>
  );
}

export default async function BuildPage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const parsed = BuildQuerySchema.safeParse(sp);
  if (!parsed.success) return <InvalidRequest />;
  const q = parsed.data;
  // legacy ram32=1 links mean ram=32
  const ramGb = (q.ram32 === "1" && q.ram < 32 ? 32 : q.ram) as 16 | 32 | 64;
  const daily = q.usage === "daily";
  const request: BuildRequest = {
    budgetToman: q.budget * 1_000_000,
    ...(q.usage ? { usage: q.usage } : {}),
    games: daily ? [] : q.games,
    apps: daily ? [] : q.apps,
    resolution: q.res,
    ram32: q.ram32 === "1" || ramGb >= 32,
    ramGb,
    targetFps: q.target > 0 ? q.target : null,
  };
  const names: Record<string, string> = {};
  let response: BuildResponse;
  let custom: CustomBuildResponse | null = null;
  // a malformed `parts` link, or parts that are no longer priced / compatible
  // (400), show today's recommendations with a notice instead of an error
  let customFailed = q.parts === null;
  const customCall: Promise<CustomBuildResponse | null> = q.parts
    ? postCustomBuild(request, q.parts).catch((err: unknown) => {
        // 404 = an API deployed before the swap endpoints existed
        if (err instanceof ApiError && [400, 404, 422].includes(err.status)) {
          customFailed = true;
          return null;
        }
        throw err;
      })
    : Promise.resolve(null);
  try {
    // meta (cached 5 min) only supplies Persian names for the no-result h1
    const [built, meta, customBuilt] = await Promise.all([
      postBuild(request),
      getMeta().catch(() => null),
      customCall,
    ]);
    response = built;
    custom = customBuilt;
    if (meta) {
      for (const g of meta.games) names[g.id] = g.nameFa;
      for (const a of meta.apps ?? []) names[a.id] = a.nameFa;
    }
  } catch (err) {
    // the backend rejected the request itself (e.g. an unknown game id in a
    // hand-edited link): show the same card as a malformed URL, not error.tsx
    if (err instanceof ApiError && (err.status === 400 || err.status === 422)) return <InvalidRequest />;
    throw err;
  }
  return (
    <Container>
      <Breadcrumbs
        items={[
          { label: faBrand, href: "/" },
          { label: faBuild.crumb },
          { label: formatMillions(request.budgetToman) },
        ]}
      />
      {/* a new response (new filters/budget/swapped parts) remounts the client:
          fresh selection + explain state */}
      <BuildResultsClient
        key={`${response.explainToken}|${q.parts ? formatPartsParam(q.parts) : ""}`}
        response={response}
        names={names}
        custom={custom ? { card: custom.card, explainToken: custom.explainToken } : null}
        customFailed={customFailed}
      />
      <div className="h-8" />
    </Container>
  );
}
