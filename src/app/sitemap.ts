import type { MetadataRoute } from "next";
import { SHARED_REVALIDATE_S, fetchJson } from "@/lib/api";
import { SITE_URL } from "@/lib/site";
import { buildSitemap, type PartsPage } from "@/lib/sitemap";

// regenerate at most once an hour
export const revalidate = 3600;

export default function sitemap(): Promise<MetadataRoute.Sitemap> {
  return buildSitemap(SITE_URL, (category, page) =>
    fetchJson<PartsPage>(`/api/parts?category=${encodeURIComponent(category)}&page=${page}`, {
      revalidate: SHARED_REVALIDATE_S,
      forwardIp: false, // no browser request behind a sitemap build
    }),
  );
}
