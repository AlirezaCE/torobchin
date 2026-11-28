// Pure sitemap builder (unit-tested); src/app/sitemap.ts wires the backend in.
import type { MetadataRoute } from "next";
import { CATEGORY_VALUES } from "@/lib/view-types";

/** One page of GET /api/parts (only the fields the sitemap needs). */
export type PartsPage = { items: { id: string }[]; pages: number };
export type PartsPageFetcher = (category: string, page: number) => Promise<PartsPage>;

const STATIC_PATHS: { path: string; priority: number; changeFrequency: "daily" | "weekly" }[] = [
  { path: "/", priority: 1, changeFrequency: "daily" },
  { path: "/upgrade", priority: 0.8, changeFrequency: "weekly" },
  { path: "/about", priority: 0.5, changeFrequency: "weekly" },
];

/** Home, /upgrade, /about and every /parts/<category>: always present. */
export function staticSitemap(base: string, now: Date = new Date()): MetadataRoute.Sitemap {
  return [
    ...STATIC_PATHS.map((p) => ({ url: `${base}${p.path}`, lastModified: now, changeFrequency: p.changeFrequency, priority: p.priority })),
    ...CATEGORY_VALUES.map((c) => ({
      url: `${base}/parts/${c}`,
      lastModified: now,
      changeFrequency: "daily" as const,
      priority: 0.7,
    })),
  ];
}

/** Static entries plus /part/<id> for every product. A category whose list
 *  cannot be fetched (backend down, timeout) is skipped, so the sitemap
 *  never fails: at worst it holds only the static entries. */
export async function buildSitemap(
  base: string,
  fetchPage: PartsPageFetcher,
  { now = new Date(), maxPages = 50 }: { now?: Date; maxPages?: number } = {},
): Promise<MetadataRoute.Sitemap> {
  const entries = staticSitemap(base, now);
  const perCategory = await Promise.all(
    CATEGORY_VALUES.map(async (category) => {
      try {
        const ids: string[] = [];
        let pages = 1;
        for (let page = 1; page <= Math.min(pages, maxPages); page += 1) {
          const res = await fetchPage(category, page);
          pages = Number.isFinite(res.pages) ? res.pages : 1;
          ids.push(...res.items.map((i) => i.id));
        }
        return ids;
      } catch {
        return [];
      }
    }),
  );
  const seen = new Set<string>();
  for (const id of perCategory.flat()) {
    if (seen.has(id)) continue;
    seen.add(id);
    entries.push({
      url: `${base}/part/${encodeURIComponent(id)}`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.6,
    });
  }
  return entries;
}
