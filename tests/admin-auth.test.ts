import { createHmac } from "node:crypto";
import { describe, expect, it } from "vitest";
import {
  ADMIN_SESSION_S,
  LoginThrottle,
  isValidAdminToken,
  signAdminSession,
  verifyAdminSession,
} from "@/lib/admin-auth";

const KEY = "s3cret-admin-token";
const NOW = 1_800_000_000;

describe("admin session cookie (contract C3)", () => {
  it("signs <expiry>.<hex HMAC-SHA256(key=token, 'fy-admin:'+expiry)> with an 8h expiry", () => {
    const v = signAdminSession(NOW, KEY)!;
    const [exp, mac] = v.split(".");
    expect(Number(exp)).toBe(NOW + ADMIN_SESSION_S);
    expect(ADMIN_SESSION_S).toBe(8 * 3600);
    expect(mac).toBe(createHmac("sha256", KEY).update(`fy-admin:${exp}`).digest("hex"));
    expect(v).not.toContain(KEY);
  });

  it("accepts a valid, unexpired session", () => {
    const v = signAdminSession(NOW, KEY);
    expect(verifyAdminSession(v, NOW + 60, KEY)).toBe(true);
  });

  it("rejects an expired session", () => {
    const v = signAdminSession(NOW, KEY);
    expect(verifyAdminSession(v, NOW + ADMIN_SESSION_S, KEY)).toBe(false);
    expect(verifyAdminSession(v, NOW + ADMIN_SESSION_S + 1, KEY)).toBe(false);
  });

  it("rejects tampered values", () => {
    const v = signAdminSession(NOW, KEY)!;
    const [exp, mac] = v.split(".");
    // pushing the expiry forward breaks the signature
    expect(verifyAdminSession(`${Number(exp) + 3600}.${mac}`, NOW, KEY)).toBe(false);
    // flipped signature character
    const flipped = mac.slice(0, -1) + (mac.endsWith("0") ? "1" : "0");
    expect(verifyAdminSession(`${exp}.${flipped}`, NOW, KEY)).toBe(false);
    // signed with another token
    expect(verifyAdminSession(signAdminSession(NOW, "other-token"), NOW, KEY)).toBe(false);
    // the raw token (old cookie format) and junk
    for (const junk of [KEY, "", "abc", `${exp}.`, `.${mac}`, `${exp}.${mac}.x`, `-1.${mac}`]) {
      expect(verifyAdminSession(junk, NOW, KEY)).toBe(false);
    }
    expect(verifyAdminSession(undefined, NOW, KEY)).toBe(false);
  });

  it("is disabled when ADMIN_TOKEN is empty or change-me", () => {
    for (const env of ["", "change-me"]) {
      expect(signAdminSession(NOW, env)).toBeNull();
      expect(verifyAdminSession(signAdminSession(NOW, KEY), NOW, env)).toBe(false);
      expect(isValidAdminToken(env, env)).toBe(false);
    }
  });

  it("checks the login token in constant time and exactly", () => {
    expect(isValidAdminToken(KEY, KEY)).toBe(true);
    expect(isValidAdminToken(`${KEY} `, KEY)).toBe(false);
    expect(isValidAdminToken("", KEY)).toBe(false);
    expect(isValidAdminToken(undefined, KEY)).toBe(false);
  });
});

describe("LoginThrottle", () => {
  it("blocks an IP after 5 failures within a minute and frees it after the window", () => {
    const t = new LoginThrottle(5, 60_000);
    const t0 = 1_000_000;
    for (let i = 0; i < 4; i += 1) t.recordFailure("1.2.3.4", t0 + i);
    expect(t.isBlocked("1.2.3.4", t0 + 10)).toBe(false);
    t.recordFailure("1.2.3.4", t0 + 20);
    expect(t.isBlocked("1.2.3.4", t0 + 30)).toBe(true);
    expect(t.isBlocked("5.6.7.8", t0 + 30)).toBe(false); // per IP
    expect(t.isBlocked("1.2.3.4", t0 + 60_100)).toBe(false);
  });

  it("reset() clears an IP after a successful login", () => {
    const t = new LoginThrottle(2, 60_000);
    t.recordFailure("ip", 1);
    t.recordFailure("ip", 2);
    expect(t.isBlocked("ip", 3)).toBe(true);
    t.reset("ip");
    expect(t.isBlocked("ip", 4)).toBe(false);
  });
});
