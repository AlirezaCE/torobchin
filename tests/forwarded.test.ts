import { describe, expect, it } from "vitest";
import { clientIp, forwardedForHeaders, nearestHop } from "@/lib/forwarded";

const getter = (h: Record<string, string>) => (name: string) => h[name] ?? null;

describe("forwardedForHeaders (contract C4)", () => {
  it("forwards only the right-most hop (the address the edge proxy saw)", () => {
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "5.6.7.8" }))).toEqual({
      "X-Forwarded-For": "5.6.7.8",
    });
    // a client-written left part of the chain is never passed on
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "6.6.6.6, 5.6.7.8" }))).toEqual({
      "X-Forwarded-For": "5.6.7.8",
    });
  });

  it("a forged header cannot pick the bucket once the edge has overwritten it", () => {
    // Caddy replaces whatever the browser sent with the real peer address
    const viaEdge = getter({ "x-forwarded-for": "198.51.100.20" });
    expect(forwardedForHeaders(viaEdge)).toEqual({ "X-Forwarded-For": "198.51.100.20" });
    // a proxy that appends instead: the forged entries stay on the left
    const appended = getter({ "x-forwarded-for": "1.1.1.1, 2.2.2.2, 198.51.100.20" });
    expect(forwardedForHeaders(appended)).toEqual({ "X-Forwarded-For": "198.51.100.20" });
  });

  it("keeps IPv6 and ipv4-mapped addresses, ignores trailing commas", () => {
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "2001:db8::5 , " }))).toEqual({
      "X-Forwarded-For": "2001:db8::5",
    });
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "::ffff:127.0.0.1" }))).toEqual({
      "X-Forwarded-For": "::ffff:127.0.0.1",
    });
  });

  it("drops a nearest hop that is not an address (and does not fall back to the left)", () => {
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "5.6.7.8, evil<script>" }))).toEqual({});
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "unknown" }))).toEqual({});
  });

  it("falls back to x-real-ip", () => {
    expect(forwardedForHeaders(getter({ "x-real-ip": "5.6.7.8" }))).toEqual({ "X-Forwarded-For": "5.6.7.8" });
    expect(forwardedForHeaders(getter({ "x-real-ip": "not an ip" }))).toEqual({});
  });

  it("prefers x-forwarded-for over x-real-ip", () => {
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "1.1.1.1", "x-real-ip": "2.2.2.2" }))).toEqual({
      "X-Forwarded-For": "1.1.1.1",
    });
  });

  it("sends nothing when neither header exists or they are blank", () => {
    expect(forwardedForHeaders(getter({}))).toEqual({});
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "  ", "x-real-ip": "" }))).toEqual({});
  });
});

describe("clientIp / nearestHop", () => {
  it("takes the right-most hop, then x-real-ip, then 'unknown'", () => {
    expect(clientIp(getter({ "x-forwarded-for": "6.6.6.6, 5.6.7.8" }))).toBe("5.6.7.8");
    expect(clientIp(getter({ "x-real-ip": "9.9.9.9" }))).toBe("9.9.9.9");
    expect(clientIp(getter({}))).toBe("unknown");
  });

  it("a rotating forged left part does not change the admin throttle key", () => {
    const a = clientIp(getter({ "x-forwarded-for": "10.0.0.1, 198.51.100.20" }));
    const b = clientIp(getter({ "x-forwarded-for": "10.0.0.2, 198.51.100.20" }));
    expect(a).toBe(b);
  });

  it("nearestHop is null without an address", () => {
    expect(nearestHop(getter({ "x-forwarded-for": "," }))).toBeNull();
  });
});
