// Public base URL of the site (canonical links, sitemap, Open Graph).
// Set NEXT_PUBLIC_SITE_URL in production, e.g. https://torobchin.ir
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000").replace(/\/+$/, "");

/** Absolute URL for a site path ("/parts/gpu" -> "https://.../parts/gpu"). */
export function absoluteUrl(path: string): string {
  return `${SITE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}
