// The ONE place that knows how build-form values map to URLs such as
//   gaming: /build?budget=200&games=warzone&res=1080p&target=0&ram=16
//   work:   /build?budget=300&apps=video-edit&res=1080p&target=0&ram=16
//   daily:  /build?budget=200&usage=daily&games=&res=1080p&target=0&ram=16
//   custom: …&ram=16&parts=cpu:<id>,motherboard:<id>,ram:<id>,gpu:<id>,…
//           (a «سیستم شخصی‌سازی‌شده» card: the user swapped parts of a build)
// (old links that combine games= and apps= keep working).
// Every component must use these helpers instead of writing that URL by hand.
import type { BuildPartsMap, Category, Res, SwapCategory } from "@/lib/view-types";
import { BUDGET_DEFAULT_M, BUDGET_MAX_M, BUDGET_MIN_M, clampBudgetM } from "@/lib/budget";

// Workload ids come from the backend data (games.json / game-tiers.json /
// GameProfile / apps.json), so the client only validates the SHAPE here;
// existence is checked by the backend (unknown id -> 400 invalid).
export const WORKLOAD_ID_RE = /^[a-z0-9-]{2,40}$/;

export function isWorkloadId(value: string): boolean {
  return WORKLOAD_ID_RE.test(value);
}

/** Target-FPS chips on the build form. 0 means «بدون هدف» (no target). */
export const TARGETS = [0, 60, 144, 240];

/** RAM options in GB (ram32=1 links still work and mean ram=32). */
export const RAM_OPTIONS = [16, 32, 64] as const;
export type RamGb = (typeof RAM_OPTIONS)[number];

/** Home form step 1: what the system is for. "daily" = no graphics card. */
export const USAGES = ["gaming", "work", "daily"] as const;
export type Usage = (typeof USAGES)[number];

/** Build-form state. budgetM is in MILLION toman (200 means 200,000,000 toman).
 *  usage null = nothing chosen yet (the home form starts empty). Games and
 *  software are either/or in the form: only the list of the chosen usage is
 *  written to the URL. */
export type FormValues = {
  budgetM: number;
  usage: Usage | null;
  games: string[];
  apps: string[];
  res: Res;
  target: number;
  ram: RamGb;
};

export const DEFAULT_VALUES: FormValues = {
  budgetM: BUDGET_DEFAULT_M,
  usage: null,
  games: [],
  apps: [],
  res: "1080p",
  target: 0,
  ram: 16,
};

/** The usage a set of values stands for: the explicit choice, else inferred
 *  from the lists (old links / API shapes). Combined games + apps -> null. */
export function usageOf(v: { usage?: Usage | null; games: string[]; apps?: string[] }): Usage | null {
  if (v.usage) return v.usage;
  const apps = v.apps ?? [];
  if (v.games.length > 0 && apps.length === 0) return "gaming";
  if (apps.length > 0 && v.games.length === 0) return "work";
  return null;
}

function toQuery(v: FormValues): string {
  const parts = [`budget=${v.budgetM}`];
  const usage = usageOf(v);
  if (usage === "daily") {
    parts.push("usage=daily", "games=");
  } else if (usage === "work") {
    parts.push(`apps=${v.apps.join(",")}`);
  } else if (usage === "gaming") {
    parts.push(`games=${v.games.join(",")}`);
  } else {
    // old combined link (games + software) — keep both
    parts.push(`games=${v.games.join(",")}`);
    if (v.apps.length > 0) parts.push(`apps=${v.apps.join(",")}`);
  }
  parts.push(`res=${v.res}`, `target=${v.target}`, `ram=${v.ram}`);
  return parts.join("&");
}

/** Can the form be submitted? A purpose plus >= 1 game (gaming) or >= 1
 *  work type (work); daily needs nothing more. */
export function isSubmittable(v: FormValues): boolean {
  if (v.usage === "daily") return true;
  if (v.usage === "gaming") return v.games.length > 0;
  if (v.usage === "work") return v.apps.length > 0;
  return false;
}

/** Results page URL, e.g. /build?budget=200&games=warzone&res=1080p&target=0&ram=16.
 *  With `parts` the page also shows the custom build made of those parts. */
export function buildHref(v: FormValues, parts?: BuildPartsMap | null): string {
  return `/build?${buildQuery(v, parts)}`;
}

/** The query of a /build URL without the leading "/build?" — what /compare
 *  carries once per build. */
export function buildQuery(v: FormValues, parts?: BuildPartsMap | null): string {
  const custom = parts ? formatPartsParam(parts) : "";
  return `${toQuery(v)}${custom ? `&parts=${custom}` : ""}`;
}

// --- shareable compare (`/compare?b=<build query>&b=<build query>[&b=…]`) ----

export const COMPARE_MIN_BUILDS = 2;
export const COMPARE_MAX_BUILDS = 3;
const COMPARE_QUERY_MAX = 2000;

/** /compare URL for 2–3 builds (each = the query a /build URL has, including
 *  `parts=`, URL-encoded as one value). null when the count is out of range. */
export function compareHref(builds: { values: FormValues; parts: BuildPartsMap }[]): string | null {
  if (builds.length < COMPARE_MIN_BUILDS || builds.length > COMPARE_MAX_BUILDS) return null;
  return `/compare?${builds.map((b) => `b=${encodeURIComponent(buildQuery(b.values, b.parts))}`).join("&")}`;
}

/** The `b` values of a /compare URL: raw build queries (not yet validated),
 *  at most COMPARE_MAX_BUILDS, oversized ones dropped. */
export function parseCompareParam(raw: unknown): string[] {
  const list = Array.isArray(raw) ? raw : raw === undefined ? [] : [raw];
  return list
    .filter((v): v is string => typeof v === "string" && v.length > 0 && v.length <= COMPARE_QUERY_MAX)
    .slice(0, COMPARE_MAX_BUILDS);
}

/** "budget=200&games=a" -> { budget: "200", games: "a" } (first value wins; a
 *  leading "?" or "/build?" is ignored) — the shape the /build page schema reads. */
export function searchParamsOfQuery(query: string): Record<string, string> {
  const qs = query.includes("?") ? query.slice(query.indexOf("?") + 1) : query;
  const out: Record<string, string> = {};
  for (const [k, v] of new URLSearchParams(qs)) if (!(k in out)) out[k] = v;
  return out;
}

// --- custom build parts (`parts=cpu:<id>,motherboard:<id>,…`) --------------

/** Build categories in URL (and card) order. */
export const PART_CATEGORIES: Category[] = ["cpu", "cooler", "motherboard", "ram", "gpu", "ssd", "psu", "case"];
/** Categories with a «تعویض» button (the motherboard follows the CPU). */
export const SWAP_CATEGORIES: SwapCategory[] = ["cpu", "cooler", "ram", "gpu", "ssd", "psu", "case"];
export function isSwapCategory(c: string): c is SwapCategory {
  return (SWAP_CATEGORIES as string[]).includes(c);
}
/** Every build has these; gpu (not in daily mode) and cooler are optional. */
const REQUIRED_PARTS: Category[] = ["cpu", "motherboard", "ram", "ssd", "psu", "case"];
/** Catalog product id shape (the backend checks that it exists: 400 otherwise). */
export const PRODUCT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;

/** `cpu:<id>,motherboard:<id>,…` in PART_CATEGORIES order ("" for an empty map). */
export function formatPartsParam(parts: BuildPartsMap): string {
  return PART_CATEGORIES.filter((c) => parts[c]).map((c) => `${c}:${parts[c]}`).join(",");
}

/** The part set of a card (its parts table) as a category -> product id map. */
export function partsMapOf(parts: { category: string; productId: string }[]): BuildPartsMap {
  const out: BuildPartsMap = {};
  for (const p of parts) {
    if (PART_CATEGORIES.includes(p.category as Category)) out[p.category as Category] = p.productId;
  }
  return out;
}

/** The /build URL that reopens EXACTLY this card (request + its parts), for
 *  saved builds: it goes through the custom-build path, so the recommender is
 *  not re-run and the same parts come back. null when the parts cannot form a
 *  valid `parts=` value (a required part missing, or the value too long) —
 *  the caller then keeps the plain current URL. */
export function savedBuildUrl(
  request: Parameters<typeof valuesFromRequest>[0],
  parts: { category: string; productId: string }[],
): string | null {
  const map = partsMapOf(parts);
  if (!REQUIRED_PARTS.every((c) => map[c])) return null;
  const value = formatPartsParam(map);
  if (value.length > 1200 || !parsePartsParam(value)) return null;
  return buildHref(valuesFromRequest(request), map);
}

/** Read a `parts` URL value. Missing -> undefined; anything malformed (unknown
 *  category, bad id, duplicate, a required part missing) -> null. */
export function parsePartsParam(raw: unknown): BuildPartsMap | null | undefined {
  const s = Array.isArray(raw) ? raw[0] : raw;
  if (s === undefined || s === null || s === "") return undefined;
  if (typeof s !== "string" || s.length > 1200) return null;
  const out: BuildPartsMap = {};
  for (const entry of s.split(",")) {
    const i = entry.indexOf(":");
    const cat = entry.slice(0, i) as Category;
    const id = entry.slice(i + 1);
    if (i < 1 || !PART_CATEGORIES.includes(cat) || out[cat] !== undefined || !PRODUCT_ID_RE.test(id)) return null;
    out[cat] = id;
  }
  return REQUIRED_PARTS.every((c) => out[c]) ? out : null;
}

/** Home page URL with the form pre-filled (used by the «ویرایش» button on /build). */
export function homeHref(v: FormValues): string {
  return `/?${toQuery(v)}`;
}

/** Convert an API shape (budget in toman, nullable targetFps) to form values. */
export function valuesFromRequest(r: {
  budgetToman: number;
  usage?: Usage | null;
  games: string[];
  apps?: string[];
  resolution: Res;
  targetFps: number | null;
  ram32: boolean;
  ramGb?: number | null;
}): FormValues {
  const ram = (r.ramGb ?? (r.ram32 ? 32 : 16)) as RamGb;
  return {
    budgetM: Math.round(r.budgetToman / 1_000_000),
    usage: usageOf(r),
    games: r.games,
    apps: r.apps ?? [],
    res: r.resolution,
    target: r.targetFps ?? 0,
    ram: RAM_OPTIONS.includes(ram) ? ram : 16,
  };
}

/** A plain decimal number from a URL value ("60", "143.5"); anything else
 *  (hex, exponents, words, blanks) -> NaN. */
function urlNumber(raw: unknown): number {
  if (typeof raw === "number") return raw;
  return typeof raw === "string" && /^\s*\d+(\.\d+)?\s*$/.test(raw) ? Number(raw) : NaN;
}

/** Target FPS from a URL value: 30..360 (rounded) or 0 = «بدون هدف».
 *  Anything else (garbage, 1..29, > 360, missing) falls back to 0. Shared by
 *  parseHomeQuery and the /build page schema so both read a link the same way. */
export function parseTarget(raw: unknown): number {
  const v = urlNumber(raw);
  return Number.isFinite(v) && v >= 30 && v <= 360 ? Math.round(v) : 0;
}

/** RAM size from a URL value; anything that is not 16/32/64 -> null. */
export function parseRam(raw: unknown): RamGb | null {
  const v = urlNumber(raw);
  return (RAM_OPTIONS as readonly number[]).includes(v) ? (v as RamGb) : null;
}

type SearchParams = Record<string, string | string[] | undefined>;

function first(sp: SearchParams, key: string): string | null {
  const v = sp[key];
  const s = Array.isArray(v) ? v[0] : v;
  return s ?? null;
}

/** Read ?budget=&usage=&games=&apps=&res=&target=&ram= from the home page URL.
 *  Missing or invalid values fall back to DEFAULT_VALUES (nothing selected). A budget outside the
 *  scale (old links from when prices were lower) is clamped into it, so an old
 *  80M link shows the cheapest builds instead of an error. Legacy ram32=1
 *  links keep working (ram32=1 == ram=32). */
export function parseHomeQuery(sp: SearchParams): FormValues {
  const rawBudget = first(sp, "budget");
  const budget = clampBudgetM(Number(rawBudget), BUDGET_MIN_M, BUDGET_MAX_M);
  const games = (first(sp, "games") ?? "").split(",").filter(isWorkloadId).slice(0, 3);
  const apps = (first(sp, "apps") ?? "").split(",").filter(isWorkloadId).slice(0, 3);
  const ramParsed = parseRam(first(sp, "ram"));
  const usageRaw = first(sp, "usage");
  const usage = (USAGES as readonly string[]).includes(usageRaw ?? "") ? (usageRaw as Usage) : null;
  const ram = ramParsed !== null
    ? ramParsed
    : first(sp, "ram32") === "1"
      ? 32
      : DEFAULT_VALUES.ram;
  return {
    budgetM: rawBudget !== null && Number.isFinite(budget) ? budget : DEFAULT_VALUES.budgetM,
    usage: usageOf({ usage: usage === "daily" ? "daily" : null, games: usage === "daily" ? [] : games, apps: usage === "daily" ? [] : apps }),
    games: usage === "daily" ? [] : games,
    apps: usage === "daily" ? [] : apps,
    res: first(sp, "res") === "1440p" ? "1440p" : "1080p",
    target: parseTarget(first(sp, "target")),
    ram,
  };
}
