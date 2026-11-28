// Recently viewed catalogue parts (browser-only, newest first). Pure helpers;
// the localStorage store is in use-recent-parts.ts.
export const RECENT_PARTS_KEY = "torobchin.recentParts.v1";
export const MAX_RECENT_PARTS = 8;

export type RecentPart = {
  id: string;
  name: string;
  category: string;
  imageUrl: string | null;
  /** cheapest price when the part page was viewed (null = no price then) */
  priceToman: number | null;
};

const isStr = (v: unknown): v is string => typeof v === "string" && v.length > 0;

function toPart(v: unknown): RecentPart | null {
  if (typeof v !== "object" || v === null || Array.isArray(v)) return null;
  const o = v as Record<string, unknown>;
  if (!isStr(o.id) || !isStr(o.name) || !isStr(o.category)) return null;
  const price = typeof o.priceToman === "number" && Number.isFinite(o.priceToman) ? o.priceToman : null;
  // only http(s) photos: a tampered entry must not inject another scheme
  const img = typeof o.imageUrl === "string" && /^https?:\/\//i.test(o.imageUrl) ? o.imageUrl : null;
  return { id: o.id, name: o.name, category: o.category, imageUrl: img, priceToman: price };
}

function rawList(raw: string | null | undefined): unknown[] {
  if (!raw) return [];
  try {
    const data: unknown = JSON.parse(raw);
    return Array.isArray(data) ? data : [];
  } catch {
    return [];
  }
}

/** Storage JSON -> list (bad entries and duplicates skipped, capped). */
export function parseRecent(raw: string | null | undefined, max = MAX_RECENT_PARTS): RecentPart[] {
  const seen = new Set<string>();
  const out: RecentPart[] = [];
  for (const item of rawList(raw)) {
    const p = toPart(item);
    if (p && !seen.has(p.id)) {
      seen.add(p.id);
      out.push(p);
    }
  }
  return out.slice(0, max);
}

/** Storage JSON after viewing `part`: it goes first, an older entry of the same
 *  id is dropped, the list is cut to `max`. */
export function recordIntoRaw(raw: string | null | undefined, part: RecentPart, max = MAX_RECENT_PARTS): string {
  const rest = parseRecent(raw, max).filter((p) => p.id !== part.id);
  return JSON.stringify([part, ...rest].slice(0, max));
}

/** The row shown on a page: everything but the part being viewed. */
export function recentExcluding(list: RecentPart[], currentId?: string | null): RecentPart[] {
  return currentId ? list.filter((p) => p.id !== currentId) : list;
}
