// Pure helper (no Next imports, unit-tested): which headers a server-side
// fetch from Next to Django should carry so Django sees the BROWSER's IP
// (rate limits, logs) instead of the Next server's own address.
//
// Trust model (see compose.yml / caddy/Caddyfile): in production the Next
// server is reachable ONLY through the Caddy edge proxy, which OVERWRITES
// X-Forwarded-For with the address of the peer it accepted the connection
// from. Every entry to the left of the right-most one is whatever the client
// typed and must never be believed, so only the right-most entry is used and
// forwarded. (Under plain `next dev` with no edge, Next sets the header to
// the socket peer when the browser sent none; a header the local browser
// forges only changes its own bucket.)

/** Reads an incoming request header by (lower-case) name; null = absent. */
export type HeaderGetter = (name: string) => string | null | undefined;

// An IPv4/IPv6 address, optionally "[v6]:port" or "v4:port". Anything else
// (names, "unknown", injected text) is ignored rather than forwarded.
const ADDRESS_RE = /^[0-9A-Fa-f:.[\]]{2,64}$/;

function address(value: string | null | undefined): string | null {
  const v = (value ?? "").trim();
  return ADDRESS_RE.test(v) ? v : null;
}

/** The right-most entry of x-forwarded-for (the hop the nearest proxy saw),
 *  else x-real-ip; null when neither holds an address. */
export function nearestHop(get: HeaderGetter): string | null {
  const entries = (get("x-forwarded-for") ?? "").split(",");
  for (let i = entries.length - 1; i >= 0; i--) {
    const e = entries[i].trim();
    if (!e) continue;
    // the nearest proxy's entry is the last non-empty one; if it is not an
    // address nothing to its left can be trusted either
    const ip = address(e);
    if (ip) return ip;
    break;
  }
  return address(get("x-real-ip"));
}

/** `X-Forwarded-For` = the nearest hop only (never the client-written part
 *  of the chain). Empty when there is no usable address. */
export function forwardedForHeaders(get: HeaderGetter): Record<string, string> {
  const ip = nearestHop(get);
  return ip ? { "X-Forwarded-For": ip } : {};
}

/** The client IP a request came from (the nearest hop), or "unknown". Used by
 *  the admin login throttle. */
export function clientIp(get: HeaderGetter): string {
  return nearestHop(get) ?? "unknown";
}
