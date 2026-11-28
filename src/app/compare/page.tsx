import type { Metadata } from "next";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import CompareTable, { type CompareColumn } from "@/components/saved/CompareTable";
import { buildSummaryTitle } from "@/components/build/BuildSummaryHeader";
import { ApiError, postCustomBuild } from "@/lib/api";
import { requestFromQuery, parseBuildLink } from "@/lib/build-link";
import { buildHref, parseCompareParam, valuesFromRequest, COMPARE_MIN_BUILDS } from "@/lib/build-query";
import { faBrand, faCategories } from "@/lib/fa/common";
import { faCompare } from "@/lib/fa/compare";
import { toFaDigits } from "@/lib/format";
import { invalidDetail } from "@/lib/invalid-reason";
import { createSnapshot } from "@/lib/saved-builds";
import type { BuildRequest, CustomBuildResponse } from "@/lib/view-types";

// Public, shareable comparison: the builds live in the URL, not in this
// browser's storage. Every request is priced fresh, so it is never cached.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: faCompare.pageTitle,
  robots: { index: false, follow: false },
};

type SP = Record<string, string | string[] | undefined>;

/** One `b=` value -> a table column. A failure is this column's error, never the page's. */
async function loadColumn(query: string, index: number): Promise<CompareColumn> {
  const n = toFaDigits(index + 1);
  const label = faCompare.column(n);
  const q = parseBuildLink(query);
  // a compare entry is a custom build: it must carry a valid `parts=`
  if (!q || !q.parts) return { kind: "error", id: `e${index}`, label, message: faCompare.colInvalidLink };
  const request: BuildRequest = requestFromQuery(q);
  const href = buildHref(valuesFromRequest(request), q.parts);
  const rebuild = { href: buildHref(valuesFromRequest(request)), label: faCompare.rebuild };
  let built: CustomBuildResponse;
  try {
    built = await postCustomBuild(request, q.parts);
  } catch (err) {
    if (err instanceof ApiError && err.status === 400) {
      const { reason, part } = invalidDetail(err.body);
      const gone = (reason === "unpriced" || reason === "unknown") && part;
      return {
        kind: "error",
        id: `e${index}`,
        label,
        message: gone ? faCompare.colGone(faCategories[part] ?? part) : faCompare.colIncompatible,
        action: rebuild,
      };
    }
    return { kind: "error", id: `e${index}`, label, message: faCompare.colFailed };
  }
  const known: Record<string, string> = {};
  for (const g of built.card.perGame ?? []) known[g.gameId] = g.nameFa;
  for (const a of built.card.perApp ?? []) known[a.appId] = a.nameFa;
  const build = createSnapshot({
    card: built.card,
    request,
    title: label,
    summary: buildSummaryTitle(request, known),
    url: href,
  });
  return { kind: "build", build, showSaved: false, open: { href, label: faCompare.open, ariaLabel: faCompare.openAria(label) } };
}

export default async function ComparePage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const queries = parseCompareParam(sp.b);
  const crumbs = [{ label: faBrand, href: "/" }, { label: faCompare.crumb }];

  if (queries.length < COMPARE_MIN_BUILDS) {
    return (
      <Container>
        <Breadcrumbs items={crumbs} />
        <Card large className="flex flex-col items-start gap-3">
          <h1 className="text-base font-bold text-ink">{faCompare.invalidTitle}</h1>
          <p className="text-sm text-muted leading-7">{faCompare.invalidBody}</p>
          <Button variant="primary" href="/saved">
            {faCompare.invalidCta}
          </Button>
        </Card>
        <div className="h-8" />
      </Container>
    );
  }

  // the three build calls are independent: run them together (each has its own try/catch)
  const columns = await Promise.all(queries.map(loadColumn));
  return (
    <Container>
      <Breadcrumbs items={crumbs} />
      <h1 className="text-xl font-bold text-ink mb-1">{faCompare.pageTitle}</h1>
      <p className="text-sm text-muted mb-4">{faCompare.intro}</p>
      <CompareTable columns={columns} title={faCompare.tableTitle} />
      <div className="h-8" />
    </Container>
  );
}
