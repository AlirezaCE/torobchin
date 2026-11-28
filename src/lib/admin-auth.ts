// SERVER-ONLY helper (uses node:crypto). Never import this from a "use client" file.
//
// Contract C3 (shared with backend/core): the fy_admin cookie never holds the
// raw ADMIN_TOKEN. It holds
//   <expiryUnixSeconds>.<hex HMAC-SHA256(key = ADMIN_TOKEN utf-8, msg = "fy-admin:" + expiryUnixSeconds)>
// and expires after 8 hours. Django verifies the same format.
import { createHmac, timingSafeEqual } from "node:crypto";

/** Name of the httpOnly cookie that holds the signed admin session. */
export const ADMIN_COOKIE = "fy_admin";
/** Session length (also the cookie maxAge). */
export const ADMIN_SESSION_S = 60 * 60 * 8;

/** The configured ADMIN_TOKEN, or null when admin is disabled (empty / "change-me"). */
export function adminToken(env: string | undefined = process.env.ADMIN_TOKEN): string | null {
  const t = env ?? "";
  return t && t !== "change-me" ? t : null;
}

function safeEqual(a: string, b: string): boolean {
  const x = Buffer.from(a, "utf8");
  const y = Buffer.from(b, "utf8");
  return x.length === y.length && timingSafeEqual(x, y);
}

/** True only if admin is enabled and `token` equals ADMIN_TOKEN (constant time). */
export function isValidAdminToken(token: string | undefined | null, env?: string): token is string {
  const expected = adminToken(env === undefined ? process.env.ADMIN_TOKEN : env);
  if (!expected || !token) return false;
  return safeEqual(token, expected);
}

function sign(key: string, expiry: number): string {
  return createHmac("sha256", Buffer.from(key, "utf8")).update(`fy-admin:${expiry}`, "utf8").digest("hex");
}

/** Cookie value for a fresh session, or null when admin is disabled. */
export function signAdminSession(
  nowS: number = Math.floor(Date.now() / 1000),
  env: string | undefined = process.env.ADMIN_TOKEN,
): string | null {
  const key = adminToken(env);
  if (!key) return null;
  const expiry = nowS + ADMIN_SESSION_S;
  return `${expiry}.${sign(key, expiry)}`;
}

/** True when `value` is an unexpired session signed with the current ADMIN_TOKEN. */
export function verifyAdminSession(
  value: string | undefined | null,
  nowS: number = Math.floor(Date.now() / 1000),
  env: string | undefined = process.env.ADMIN_TOKEN,
): value is string {
  const key = adminToken(env);
  if (!key || !value) return false;
  const m = /^(\d{1,12})\.([0-9a-f]{64})$/.exec(value);
  if (!m) return false;
  const expiry = Number(m[1]);
  if (!Number.isSafeInteger(expiry) || expiry <= nowS) return false;
  return safeEqual(m[2], sign(key, expiry));
}

// --- failed-login throttle (in memory, per IP; resets when the server restarts)

export const LOGIN_MAX_FAILURES = 5;
export const LOGIN_WINDOW_MS = 60_000;

export class LoginThrottle {
  private failures = new Map<string, number[]>();
  constructor(
    private max = LOGIN_MAX_FAILURES,
    private windowMs = LOGIN_WINDOW_MS,
  ) {}

  private recent(ip: string, now: number): number[] {
    const list = (this.failures.get(ip) ?? []).filter((t) => now - t < this.windowMs);
    if (list.length) this.failures.set(ip, list);
    else this.failures.delete(ip);
    return list;
  }

  /** True when this IP already failed `max` times inside the window. */
  isBlocked(ip: string, now = Date.now()): boolean {
    return this.recent(ip, now).length >= this.max;
  }

  recordFailure(ip: string, now = Date.now()): void {
    const list = this.recent(ip, now);
    list.push(now);
    this.failures.set(ip, list);
    // keep memory bounded if many IPs hammer the form
    if (this.failures.size > 10_000) {
      const oldest = this.failures.keys().next().value;
      if (oldest !== undefined) this.failures.delete(oldest);
    }
  }

  reset(ip: string): void {
    this.failures.delete(ip);
  }
}
