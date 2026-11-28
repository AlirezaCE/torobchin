import { describe, expect, it } from "vitest";
import { BuildQuerySchema } from "@/lib/schemas";
import { parseHomeQuery, parseRam, parseTarget } from "@/lib/build-query";

const GARBAGE = ["abc", "", " ", "-5", "1e9", "NaN", "Infinity", "29", "361", "16.5", "0x10", "۶۰"];

describe("target / ram: /build schema and home parser read links the same way", () => {
  it("parseTarget keeps 30..360 (rounded) and maps everything else to 0", () => {
    expect(parseTarget("60")).toBe(60);
    expect(parseTarget("30")).toBe(30);
    expect(parseTarget("360")).toBe(360);
    expect(parseTarget("143.6")).toBe(144);
    expect(parseTarget(undefined)).toBe(0);
    expect(parseTarget(null)).toBe(0);
    for (const g of GARBAGE) expect(parseTarget(g)).toBe(0);
  });

  it("parseRam accepts only 16/32/64", () => {
    expect(parseRam("16")).toBe(16);
    expect(parseRam("32")).toBe(32);
    expect(parseRam("64")).toBe(64);
    for (const g of [...GARBAGE, "8", "128", undefined]) expect(parseRam(g)).toBeNull();
  });

  it("garbage target/ram no longer invalidates the /build page", () => {
    for (const g of GARBAGE) {
      const r = BuildQuerySchema.safeParse({ budget: "200", games: "warzone", target: g, ram: g });
      expect(r.success, `value ${JSON.stringify(g)}`).toBe(true);
      if (r.success) {
        expect(r.data.target).toBe(0);
        expect(r.data.ram).toBe(16);
      }
    }
  });

  it("both parsers agree on every target/ram value", () => {
    for (const v of [...GARBAGE, "0", "60", "144", "240", "16", "32", "64", "200"]) {
      const sp = { budget: "200", games: "warzone", target: v, ram: v };
      const schema = BuildQuerySchema.parse(sp);
      const home = parseHomeQuery(sp);
      expect(schema.target, `target ${v}`).toBe(home.target);
      expect(schema.ram, `ram ${v}`).toBe(home.ram);
    }
  });

  it("repeated params use the first value", () => {
    const q = BuildQuerySchema.parse({ budget: "200", games: "warzone", target: ["144", "60"], ram: ["32", "16"] });
    expect(q.target).toBe(144);
    expect(q.ram).toBe(32);
  });

  it("budget garbage is still rejected", () => {
    expect(BuildQuerySchema.safeParse({ budget: "abc", target: "60" }).success).toBe(false);
  });
});
