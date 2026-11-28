// The «نمونهٔ نتیجه» block of the home page: ONE real build, the same request
// the «۲۰۰ میلیون • وارزون • 1080p» preset produces, fetched on the server and
// cached for 10 minutes (shared by every visitor, so no browser IP is forwarded).
import { cache } from "react";
import { fetchJson } from "@/lib/api";
import type { BuildRequest, BuildResponse } from "@/lib/view-types";

export const SAMPLE_REVALIDATE_S = 600;
const SAMPLE_TIMEOUT_MS = 10_000;

/** Same body the /build page sends for /build?budget=200&games=warzone&res=1080p&target=0&ram=16 */
export const SAMPLE_REQUEST: BuildRequest = {
  budgetToman: 200_000_000,
  games: ["warzone"],
  apps: [],
  resolution: "1080p",
  ram32: false,
  ramGb: 16,
  targetFps: null,
};

/** null on any error or an empty answer: the home page then renders nothing.
 *  cache() = the freshness line and the cards share one call per render. */
export const getSampleBuild = cache(async (): Promise<BuildResponse | null> => {
  try {
    const data = await fetchJson<BuildResponse>("/api/build", {
      method: "POST",
      body: SAMPLE_REQUEST,
      revalidate: SAMPLE_REVALIDATE_S,
      timeoutMs: SAMPLE_TIMEOUT_MS,
    });
    return Array.isArray(data.cards) && data.cards.length > 0 ? data : null;
  } catch {
    return null;
  }
});
