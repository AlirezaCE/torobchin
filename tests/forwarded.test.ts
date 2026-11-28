import { describe, expect, it } from "vitest";
import { clientIp, forwardedForHeaders } from "@/lib/forwarded";

const getter = (h: Record<string, string>) => (name: string) => h[name] ?? null;

describe("forwardedForHeaders (contract C4)", () => {
  it("forwards the incoming x-forwarded-for chain as is", () => {
    expect(forwardedForHeaders(getter({ "x-forwarded-for": "5.6.7.8, 10.0.0.1" }))).toEqual({
      "X-Forwarded-For": "5.6.7.8, 10.0.0.1",
    });
  });

  it("falls back to x-real-ip", () => {
    expect(forwardedForHeaders(getter({ "x-real-ip": "5.6.7.8" }))).toEqual({ "X-Forwarded-For": "5.6.7.8" });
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

describe("clientIp", () => {
  it("takes the first hop, then x-real-ip, then 'unknown'", () => {
    expect(clientIp(getter({ "x-forwarded-for": "5.6.7.8, 10.0.0.1" }))).toBe("5.6.7.8");
    expect(clientIp(getter({ "x-real-ip": "9.9.9.9" }))).toBe("9.9.9.9");
    expect(clientIp(getter({}))).toBe("unknown");
  });
});
