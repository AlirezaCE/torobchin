// Saved builds (no accounts): pure helpers. A saved build is a SNAPSHOT of one
// recommendation card as it looked on the save date (prices included); the
// browser store lives in use-saved-builds.ts. Nothing here touches `window`,
// so it is unit-tested in the node environment.
import { faBuild } from "@/lib/fa/build";
import { faCategories } from "@/lib/fa/common";
import { faSaved } from "@/lib/fa/saved";
import { faUpgrade } from "@/lib/fa/upgrade";
import { formatToman, toFaDigits } from "@/lib/format";
import type { BuildRequest, CardSpecs, RecCard } from "@/lib/view-types";

export const SAVED_BUILDS_KEY = "torobchin.savedBuilds.v1";
export const MAX_SAVED = 20;
export const MAX_COMPARE = 3;

export type SpecKey = "cpu" | "gpu" | "ram" | "storage";
export type SavedSpecRow = { key: SpecKey; label: string; value: string; latin: boolean };

export type SavedPart = {
  category: string;
  /** the shop's listing title when known, else the product name */
  name: string;
  productId: string;
  priceToman: number;
  url: string;
};

export type SavedGameLine = { gameId: string; nameFa: string; fps: number; approx: boolean };
export type SavedAppLine = { appId: string; nameFa: string; levelId: string | null; levelFa: string | null; score: number };

export type SavedBuild = {
  id: string;
  /** ISO date */
  savedAt: string;
  /** the /build URL (path + query) that produced the card */
  url: string;
  /** card kind: value / best / stretch / target (Badge variant) */
  badge: string;
  /** card title, e.g. «به‌صرفه‌ترین» */
  title: string;
  /** the request in words, e.g. «سیستم ۳۰۰ میلیونی برای وارزون» */
  summary: string;
  totalToman: number;
  specs: SavedSpecRow[];
  perGame: SavedGameLine[];
  perApp: SavedAppLine[];
  parts: SavedPart[];
};

// ---------------------------------------------------------------- spec rows

/** 1000 GB -> «۱ ترابایت», 512 -> «۵۱۲ گیگابایت». */
function capacityFa(gb: number | null): string | null {
  if (gb === null) return null;
  if (gb >= 1000 && gb % 1000 === 0) return faBuild.specs.tb(toFaDigits(gb / 1000));
  return faBuild.specs.gb(toFaDigits(gb));
}

function joinSpec(type: string | null, gb: number | null): string {
  return [type, capacityFa(gb)].filter(Boolean).join(" • ");
}

/** The four «what each part is» rows of a card, in display order. */
export function specRowsOf(specs: CardSpecs): SavedSpecRow[] {
  return [
    { key: "ram", label: faBuild.specs.ram, value: joinSpec(specs.ram.type, specs.ram.capacityGb), latin: false },
    { key: "storage", label: faBuild.specs.storage, value: joinSpec(specs.storage.type, specs.storage.capacityGb), latin: false },
    { key: "cpu", label: faBuild.specs.cpu, value: specs.cpu, latin: true },
    specs.gpu === null
      ? { key: "gpu", label: faBuild.specs.gpu, value: faBuild.specs.noGpu, latin: false }
      : { key: "gpu", label: faBuild.specs.gpu, value: specs.gpu, latin: true },
  ];
}

// ---------------------------------------------------------------- id

/** FNV-1a 32-bit, as 8 hex chars. */
function fnv1a(s: string, seed = 0x811c9dc5): string {
  let h = seed >>> 0;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
}

/** Key order and list order must not change the id. */
function canonicalRequest(req: BuildRequest): string {
  const r: Record<string, unknown> = {
    ...req,
    games: [...req.games].sort(),
    apps: [...(req.apps ?? [])].sort(),
  };
  return JSON.stringify(
    Object.keys(r)
      .sort()
      .filter((k) => r[k] !== undefined)
      .map((k) => [k, r[k]]),
  );
}

/** Stable id: the same parts for the same request is the same saved build. */
export function savedBuildId(productIds: string[], request: BuildRequest): string {
  const s = `${[...productIds].sort().join(",")}|${canonicalRequest(request)}`;
  return `b${fnv1a(s)}${fnv1a(s, 0x01000193)}`;
}

// ---------------------------------------------------------------- snapshot

function partName(p: RecCard["parts"][number]): string {
  const t = p.offerTitle?.trim();
  return t ? t : p.name;
}

export function createSnapshot({
  card,
  request,
  title,
  summary,
  url,
  now = new Date(),
}: {
  card: RecCard;
  request: BuildRequest;
  title: string;
  summary: string;
  url: string;
  now?: Date;
}): SavedBuild {
  const daily = card.scoreKind === "daily";
  return {
    id: savedBuildId(
      card.parts.map((p) => p.productId),
      request,
    ),
    savedAt: now.toISOString(),
    url,
    badge: card.id,
    title,
    summary,
    totalToman: card.totalToman,
    specs: card.specs ? specRowsOf(card.specs) : [],
    perGame: daily
      ? []
      : (card.perGame ?? []).map((g) => ({ gameId: g.gameId, nameFa: g.nameFa, fps: Math.round(g.fps), approx: !!g.approx })),
    perApp: daily
      ? []
      : (card.perApp ?? []).map((a) => ({
          appId: a.appId,
          nameFa: a.nameFa,
          levelId: a.level?.id ?? null,
          levelFa: a.level?.nameFa ?? null,
          score: Math.round(a.score),
        })),
    parts: card.parts.map((p) => ({
      category: p.category,
      name: partName(p),
      productId: p.productId,
      priceToman: p.priceToman,
      url: p.url,
    })),
  };
}

// ---------------------------------------------------------------- list ops

/** Newest first; re-saving moves the build to the top; the oldest beyond `max` are dropped. */
export function addSaved(list: SavedBuild[], build: SavedBuild, max = MAX_SAVED): SavedBuild[] {
  return [build, ...list.filter((b) => b.id !== build.id)].slice(0, max);
}

export function removeSaved(list: SavedBuild[], id: string): SavedBuild[] {
  return list.filter((b) => b.id !== id);
}

// ---------------------------------------------------------------- parse

const isStr = (v: unknown): v is string => typeof v === "string";
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function arr<T>(v: unknown, ok: (x: unknown) => x is T): T[] | null {
  if (!Array.isArray(v)) return null;
  return v.every(ok) ? (v as T[]) : null;
}

const isSpec = (v: unknown): v is SavedSpecRow =>
  isObj(v) && isStr(v.key) && isStr(v.label) && isStr(v.value) && typeof v.latin === "boolean";
const isGame = (v: unknown): v is SavedGameLine =>
  isObj(v) && isStr(v.gameId) && isStr(v.nameFa) && isNum(v.fps) && typeof v.approx === "boolean";
const isApp = (v: unknown): v is SavedAppLine =>
  isObj(v) &&
  isStr(v.appId) &&
  isStr(v.nameFa) &&
  (v.levelId === null || isStr(v.levelId)) &&
  (v.levelFa === null || isStr(v.levelFa)) &&
  isNum(v.score);
const isPart = (v: unknown): v is SavedPart =>
  isObj(v) && isStr(v.category) && isStr(v.name) && isStr(v.productId) && isNum(v.priceToman) && isStr(v.url);

function toBuild(v: unknown): SavedBuild | null {
  if (!isObj(v)) return null;
  const { id, savedAt, url, badge, title, summary, totalToman } = v;
  if (!isStr(id) || !isStr(savedAt) || Number.isNaN(Date.parse(savedAt))) return null;
  // only our own results page: a tampered entry must not become an open redirect
  if (!isStr(url) || !/^\/build(\?|$)/.test(url)) return null;
  if (!isStr(badge) || !isStr(title) || !isStr(summary) || !isNum(totalToman)) return null;
  const specs = arr(v.specs, isSpec);
  const perGame = arr(v.perGame, isGame);
  const perApp = arr(v.perApp, isApp);
  const parts = arr(v.parts, isPart);
  if (!specs || !perGame || !perApp || !parts) return null;
  return { id, savedAt, url, badge, title, summary, totalToman, specs, perGame, perApp, parts };
}

/** Storage JSON -> list. Corrupted JSON or a wrong shape -> []; bad entries are skipped. */
export function parseSaved(raw: string | null | undefined): SavedBuild[] {
  if (!raw) return [];
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  const seen = new Set<string>();
  const out: SavedBuild[] = [];
  for (const item of data) {
    const b = toBuild(item);
    if (b && !seen.has(b.id)) {
      seen.add(b.id);
      out.push(b);
    }
  }
  return out.slice(0, MAX_SAVED);
}

export function serializeSaved(list: SavedBuild[]): string {
  return JSON.stringify(list);
}

// Writes work on the RAW stored array, not on the parsed list: an entry that
// fails today's validator (older/newer format, a stricter future check) is
// left exactly as it is instead of being dropped by the next save/delete.

function rawItems(raw: string | null | undefined): unknown[] {
  if (!raw) return [];
  try {
    const data: unknown = JSON.parse(raw);
    return Array.isArray(data) ? data : [];
  } catch {
    return []; // unreadable JSON cannot be preserved
  }
}

const rawId = (item: unknown): string | null => (isObj(item) && isStr(item.id) ? item.id : null);

/** Storage JSON after saving `build`: newest first, a re-save replaces the same
 *  id, only VALID entries count towards (and are trimmed by) `max`; invalid
 *  raw entries are kept untouched. */
export function saveIntoRaw(raw: string | null | undefined, build: SavedBuild, max = MAX_SAVED): string {
  const rest = rawItems(raw).filter((item) => rawId(item) !== build.id);
  let valid = 1; // the new build
  const kept = rest.filter((item) => {
    if (toBuild(item) === null) return true;
    valid += 1;
    return valid <= max;
  });
  return JSON.stringify([build, ...kept]);
}

/** Storage JSON after deleting the entry `id`; everything else is kept as is. */
export function removeFromRaw(raw: string | null | undefined, id: string): string {
  return JSON.stringify(rawItems(raw).filter((item) => rawId(item) !== id));
}

// ---------------------------------------------------------------- compare

export type CompareCell = { text: string; sub?: string; latin?: boolean };
export type CompareRow = {
  key: string;
  group: "total" | "spec" | "game" | "app" | "part";
  label: string;
  /** one per build, null = this build has no such row («—») */
  cells: (CompareCell | null)[];
  /** indexes of the cheapest cells (price rows only, empty when all equal) */
  lowest: number[];
};

const CATEGORY_ORDER = ["cpu", "gpu", "motherboard", "ram", "ssd", "psu", "case", "cooler"];
const SPEC_ORDER: SpecKey[] = ["cpu", "gpu", "ram", "storage"];

function lowestOf(values: (number | null)[]): number[] {
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length < 2) return [];
  const min = Math.min(...nums);
  if (min === Math.max(...nums)) return [];
  return values.flatMap((v, i) => (v === min ? [i] : []));
}

/** One column's re-priced total for the «قیمت امروز» row (null = not known). */
export type TodayColumn = { total: number; cell: CompareCell } | null;

/** Union of rows across the builds: total, an optional «today» row, specs,
 *  every game / app seen in any build, and the per-category part prices
 *  (cheapest marked). A null build is a column that could not be loaded (the
 *  /compare page): every cell of it is «—». */
export function compareRows(builds: (SavedBuild | null)[], today?: TodayColumn[]): CompareRow[] {
  const rows: CompareRow[] = [];
  const real = builds.filter((b): b is SavedBuild => b !== null);

  const totals = builds.map((b) => (b ? b.totalToman : null));
  const hasToday = !!today && today.some((t) => t !== null);
  rows.push({
    key: "total",
    group: "total",
    label: hasToday ? faSaved.rowTotalSaved : faSaved.rowTotal,
    cells: totals.map((t) => (t === null ? null : { text: formatToman(t) })),
    lowest: lowestOf(totals),
  });

  if (today && hasToday) {
    rows.push({
      key: "today",
      group: "total",
      label: faSaved.today.row,
      cells: builds.map((_, i) => today[i]?.cell ?? null),
      lowest: lowestOf(builds.map((_, i) => today[i]?.total ?? null)),
    });
  }

  for (const key of SPEC_ORDER) {
    const label = real.flatMap((b) => b.specs.filter((s) => s.key === key))[0]?.label;
    if (!label) continue;
    rows.push({
      key: `spec:${key}`,
      group: "spec",
      label,
      cells: builds.map((b) => {
        const s = b?.specs.find((x) => x.key === key);
        return s && s.value ? { text: s.value, latin: s.latin } : null;
      }),
      lowest: [],
    });
  }

  const games = new Map<string, string>();
  for (const b of real) for (const g of b.perGame) if (!games.has(g.gameId)) games.set(g.gameId, g.nameFa);
  for (const [gameId, nameFa] of games) {
    rows.push({
      key: `game:${gameId}`,
      group: "game",
      label: nameFa,
      cells: builds.map((b) => {
        const g = b?.perGame.find((x) => x.gameId === gameId);
        return g ? { text: faBuild.fpsLine(toFaDigits(g.fps)), sub: g.approx ? faBuild.approxBadge : undefined } : null;
      }),
      lowest: [],
    });
  }

  const apps = new Map<string, string>();
  for (const b of real) for (const a of b.perApp) if (!apps.has(a.appId)) apps.set(a.appId, a.nameFa);
  for (const [appId, nameFa] of apps) {
    rows.push({
      key: `app:${appId}`,
      group: "app",
      label: nameFa,
      cells: builds.map((b) => {
        const a = b?.perApp.find((x) => x.appId === appId);
        if (!a) return null;
        return { text: a.levelFa ?? faUpgrade.appScore(toFaDigits(a.score)) };
      }),
      lowest: [],
    });
  }

  const cats = new Set(real.flatMap((b) => b.parts.map((p) => p.category)));
  const ordered = [
    ...CATEGORY_ORDER.filter((c) => cats.has(c)),
    ...[...cats].filter((c) => !CATEGORY_ORDER.includes(c)).sort(),
  ];
  for (const cat of ordered) {
    const prices = builds.map((b) => {
      const ps = b?.parts.filter((p) => p.category === cat) ?? [];
      return ps.length ? ps.reduce((s, p) => s + p.priceToman, 0) : null;
    });
    rows.push({
      key: `part:${cat}`,
      group: "part",
      label: faCategories[cat] ?? cat,
      cells: builds.map((b, i) => {
        const price = prices[i];
        if (!b || price === null || price === undefined) return null;
        const names = b.parts.filter((p) => p.category === cat).map((p) => p.name);
        return { text: formatToman(price), sub: names.join(" + ") };
      }),
      lowest: lowestOf(prices),
    });
  }

  return rows;
}
