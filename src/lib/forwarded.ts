// Pure helper (no Next imports, unit-tested): which headers a server-side
// fetch from Next to Django should carry so Django sees the BROWSER's IP
// (rate limits, logs) instead of the Next server's own address.

/** Reads an incoming request header by (lower-case) name; null = absent. */
export type HeaderGetter = (name: string) => string | null | undefined;

/** `X-Forwarded-For` = incoming `x-forwarded-for` (the whole chain, so the
 *  proxy hops stay visible) or else `x-real-ip`. Empty when neither exists. */
export function forwardedForHeaders(get: HeaderGetter): Record<string, string> {
  const xff = (get("x-forwarded-for") ?? "").trim();
  if (xff) return { "X-Forwarded-For": xff };
  const realIp = (get("x-real-ip") ?? "").trim();
  if (realIp) return { "X-Forwarded-For": realIp };
  return {};
}

/** The client IP a request came from (first hop of x-forwarded-for, else
 *  x-real-ip), or "unknown". Used by the admin login throttle. */
export function clientIp(get: HeaderGetter): string {
  const xff = (get("x-forwarded-for") ?? "").split(",")[0]?.trim();
  if (xff) return xff;
  const realIp = (get("x-real-ip") ?? "").trim();
  return realIp || "unknown";
}
