// Re-pricing saved builds with today's prices (F2). Pure helpers, unit-tested;
// the hook that calls the API is use-reprice.ts.
import { buildHref, compareHref, formatPartsParam, parsePartsParam, partsMapOf, valuesFromRequest } from "@/lib/build-query";
import { parseBuildLink, requestFromQuery } from "@/lib/build-link";
import { priceAmountText } from "@/lib/card-delta";
import { faCategories } from "@/lib/fa/common";
import { faSaved } from "@/lib/fa/saved";
import { formatToman } from "@/lib/format";
import type { SavedBuild, TodayColumn } from "@/lib/saved-builds";
import type { BuildPartsMap, BuildRequest, Category, InvalidReason } from "@/lib/view-types";

/** sessionStorage key of the re-price cache. */
export const REPRICE_CACHE_KEY = "torobchin.reprice.v1";
/** A re-priced result is reused for this long (the build endpoints are rate-limited). */
export const REPRICE_TTL_MS = 10 * 60 * 1000;
/** At most this many builds are re-priced without a click. */
export const AUTO_REPRICE_MAX = 6;
/** Under 1000 toman counts as «بدون تغییر» (same rule as the card deltas). */
const SAME_BELOW = 1000;

export type RepriceInput = { request: BuildRequest; parts: BuildPartsMap };

export type RepriceResult =
  | { kind: "ok"; at: number; totalToman: number }
  /** 400: a part is gone (unknown / unpriced) or the set no longer fits together */
  | { kind: "gone"; at: number; reason: InvalidReason | null; part: Category | null };

/** What to send to POST /api/build/custom for a saved build: the request from
 *  its URL, the parts from its stored product ids (so old entries whose URL has
 *  no `parts=` still work). null = the data cannot form a valid part set. */
export function repriceInputOf(build: SavedBuild): RepriceInput | null {
  const q = parseBuildLink(build.url);
  if (!q) return null;
  const parts = partsMapOf(build.parts);
  // the same validity rule as a `parts=` URL value (all required parts, ids well formed)
  if (!parsePartsParam(formatPartsParam(parts))) return null;
  return { request: requestFromQuery(q), parts };
}

/** The plain recommender URL of a saved build (no fixed parts). */
export function plainBuildHref(build: SavedBuild): string {
  const q = parseBuildLink(build.url);
  return q ? buildHref(valuesFromRequest(requestFromQuery(q))) : "/";
}

export type TodayView = {
  tone: "cheaper" | "pricier" | "same";
  /** «امروز: X تومان — N میلیون ارزان‌تر از روز ذخیره» */
  text: string;
  /** only the change: «N میلیون ارزان‌تر از روز ذخیره» / «بدون تغییر» */
  delta: string;
};

/** «امروز: X تومان — N میلیون ارزان‌تر از روز ذخیره» / «… — بدون تغییر». */
export function todayText(savedToman: number, todayToman: number): TodayView {
  const diff = todayToman - savedToman;
  const total = formatToman(todayToman);
  if (Math.abs(diff) < SAME_BELOW) {
    return { tone: "same", text: faSaved.today.line(total, faSaved.today.same), delta: faSaved.today.same };
  }
  const amount = priceAmountText(Math.abs(diff));
  const delta = diff > 0 ? faSaved.today.pricier(amount) : faSaved.today.cheaper(amount);
  return { tone: diff > 0 ? "pricier" : "cheaper", text: faSaved.today.line(total, delta), delta };
}

/** The «قیمت امروز» cell of the compare table for one column. */
export function todayColumn(build: SavedBuild, result: RepriceResult | undefined): TodayColumn {
  if (!result || result.kind !== "ok") return null;
  return { total: result.totalToman, cell: { text: formatToman(result.totalToman), sub: todayText(build.totalToman, result.totalToman).delta } };
}

/** Message for a build that cannot be re-priced (400). */
export function goneText(r: Extract<RepriceResult, { kind: "gone" }>): string {
  const unpriced = r.reason === "unpriced" || r.reason === "unknown";
  if (unpriced && r.part) return faSaved.today.partGone(faCategories[r.part] ?? r.part);
  return faSaved.today.invalid;
}

// ---- session cache (10 minutes) -------------------------------------------

type CacheShape = Record<string, RepriceResult>;

function isResult(v: unknown): v is RepriceResult {
  if (typeof v !== "object" || v === null) return false;
  const o = v as Record<string, unknown>;
  if (typeof o.at !== "number") return false;
  if (o.kind === "ok") return typeof o.totalToman === "number" && Number.isFinite(o.totalToman);
  return o.kind === "gone";
}

/** Raw sessionStorage JSON -> the results younger than the TTL. */
export function parseRepriceCache(raw: string | null | undefined, now = Date.now()): CacheShape {
  if (!raw) return {};
  try {
    const data: unknown = JSON.parse(raw);
    if (typeof data !== "object" || data === null || Array.isArray(data)) return {};
    const out: CacheShape = {};
    for (const [id, v] of Object.entries(data)) {
      if (isResult(v) && now - v.at < REPRICE_TTL_MS && now >= v.at - 60_000) out[id] = v;
    }
    return out;
  } catch {
    return {};
  }
}

/** Raw JSON after storing `result` for build `id` (expired entries are dropped). */
export function putRepriceCache(raw: string | null | undefined, id: string, result: RepriceResult, now = Date.now()): string {
  return JSON.stringify({ ...parseRepriceCache(raw, now), [id]: result });
}

/** Builds that still need a price check: re-priceable, no fresh result. */
export function needsCheck(builds: SavedBuild[], results: Record<string, RepriceResult>): SavedBuild[] {
  return builds.filter((b) => !results[b.id] && repriceInputOf(b) !== null);
}

/** The public /compare URL of 2–3 saved builds (each as its own build query,
 *  parts included). null = a build cannot be expressed (or the count is off). */
export function savedCompareHref(builds: SavedBuild[]): string | null {
  const items: { values: ReturnType<typeof valuesFromRequest>; parts: BuildPartsMap }[] = [];
  for (const b of builds) {
    const input = repriceInputOf(b);
    if (!input) return null;
    items.push({ values: valuesFromRequest(input.request), parts: input.parts });
  }
  return compareHref(items);
}
