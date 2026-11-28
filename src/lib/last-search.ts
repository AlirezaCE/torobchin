// «آخرین جستجو»: the home form values of the last successful submit (this
// browser only). Stored as the build query string, so reading it back goes
// through the same parser as a /?budget=… link (invalid pieces fall back to
// defaults; a search that is no longer submittable is dropped).
import { buildQuery, isSubmittable, parseHomeQuery, searchParamsOfQuery, usageOf, type FormValues } from "@/lib/build-query";
import { faBuild } from "@/lib/fa/build";
import { formatMillions } from "@/lib/format";

export const LAST_SEARCH_KEY = "torobchin.lastSearch.v1";

/** Storage JSON for `values`. */
export function serializeLastSearch(values: FormValues, now = Date.now()): string {
  return JSON.stringify({ q: buildQuery(values), at: now });
}

/** Storage JSON -> values, or null (missing, corrupt, or not submittable). */
export function parseLastSearch(raw: string | null | undefined): FormValues | null {
  if (!raw) return null;
  try {
    const data: unknown = JSON.parse(raw);
    const q = typeof data === "object" && data !== null ? (data as { q?: unknown }).q : null;
    if (typeof q !== "string" || q.length > 600) return null;
    const values = parseHomeQuery(searchParamsOfQuery(q));
    return isSubmittable(values) ? values : null;
  } catch {
    return null;
  }
}

/** Same selection? (budget, usage, lists in any order, monitor, target, RAM) */
export function sameSearch(a: FormValues, b: FormValues): boolean {
  const sorted = (l: string[]) => [...l].sort().join(",");
  return (
    a.budgetM === b.budgetM &&
    usageOf(a) === usageOf(b) &&
    sorted(a.games) === sorted(b.games) &&
    sorted(a.apps) === sorted(b.apps) &&
    a.res === b.res &&
    a.target === b.target &&
    a.ram === b.ram
  );
}

/** «۳۰۰ میلیون • وارزون، کانتر • 1080p» (names from `names`, ids as a fallback). */
export function lastSearchSummary(v: FormValues, names: Record<string, string>): string {
  const usage = usageOf(v);
  const parts = [formatMillions(v.budgetM * 1_000_000)];
  if (usage === "daily") {
    parts.push(faBuild.usageDaily);
  } else {
    const ids = usage === "work" ? v.apps : v.games;
    parts.push(ids.map((id) => names[id] ?? id).join("، "));
    if (usage === "gaming") parts.push(v.res);
  }
  return parts.join(" • ");
}
