// Hosts whose product photos go through next/image (/_next/image). Shared by
// next.config.ts (images.remotePatterns) and ProductImage. Any other host is
// still shown, as a plain lazy <img>.
export const OPTIMIZED_IMAGE_HOSTS = ["image.torob.com"] as const;

/** true when the URL is an https image on an optimizable host. */
export function isOptimizableImage(src: string): boolean {
  try {
    const u = new URL(src);
    return u.protocol === "https:" && (OPTIMIZED_IMAGE_HOSTS as readonly string[]).includes(u.hostname) && u.port === "";
  } catch {
    return false;
  }
}
