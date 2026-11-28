import { describe, expect, it } from "vitest";
import {
  DEFAULT_VALUES,
  buildHref,
  formatPartsParam,
  isSwapCategory,
  parsePartsParam,
  partsMapOf,
  homeHref,
  isSubmittable,
  parseHomeQuery,
  usageOf,
  valuesFromRequest,
  type FormValues,
} from "@/lib/build-query";
import { BuildQuerySchema } from "@/lib/schemas";

const sp = (href: string) => Object.fromEntries(new URL(`http://x${href}`).searchParams);
const base: FormValues = { ...DEFAULT_VALUES, budgetM: 200, res: "1080p", target: 0, ram: 16 };

describe("home form -> /build URLs (2026-11-25 two-step flow)", () => {
  it("writes the three agreed URL shapes", () => {
    expect(buildHref({ ...base, usage: "gaming", games: ["warzone"] })).toBe(
      "/build?budget=200&games=warzone&res=1080p&target=0&ram=16",
    );
    expect(buildHref({ ...base, budgetM: 300, usage: "work", apps: ["video-edit"] })).toBe(
      "/build?budget=300&apps=video-edit&res=1080p&target=0&ram=16",
    );
    expect(buildHref({ ...base, usage: "daily" })).toBe("/build?budget=200&usage=daily&games=&res=1080p&target=0&ram=16");
  });

  it("games and software are either/or: only the chosen list is written", () => {
    const v = { ...base, usage: "work" as const, games: ["cs2"], apps: ["design"] };
    expect(buildHref(v)).toBe("/build?budget=200&apps=design&res=1080p&target=0&ram=16");
  });

  it("keeps old combined links (no usage) combined", () => {
    const v = valuesFromRequest({ budgetToman: 200e6, games: ["warzone"], apps: ["design"], resolution: "1080p", targetFps: null, ram32: false });
    expect(v.usage).toBeNull();
    expect(buildHref(v)).toBe("/build?budget=200&games=warzone&apps=design&res=1080p&target=0&ram=16");
  });

  it("starts empty and needs a purpose plus a game / work type", () => {
    expect(parseHomeQuery({})).toEqual(DEFAULT_VALUES);
    expect(DEFAULT_VALUES.usage).toBeNull();
    expect(DEFAULT_VALUES.games).toEqual([]);
    expect(isSubmittable(base)).toBe(false);
    expect(isSubmittable({ ...base, usage: "gaming" })).toBe(false);
    expect(isSubmittable({ ...base, usage: "gaming", games: ["cs2"] })).toBe(true);
    expect(isSubmittable({ ...base, usage: "work" })).toBe(false);
    expect(isSubmittable({ ...base, usage: "work", apps: ["cad"] })).toBe(true);
    expect(isSubmittable({ ...base, usage: "daily" })).toBe(true);
  });

  it("«ویرایش» pre-fills the right step for each kind of request", () => {
    const daily = valuesFromRequest({ budgetToman: 200e6, usage: "daily", games: [], apps: [], resolution: "1080p", targetFps: null, ram32: false, ramGb: 16 });
    expect(parseHomeQuery(sp(homeHref(daily))).usage).toBe("daily");
    const work = valuesFromRequest({ budgetToman: 300e6, games: [], apps: ["video-edit"], resolution: "1080p", targetFps: null, ram32: true, ramGb: 32 });
    expect(parseHomeQuery(sp(homeHref(work)))).toMatchObject({ usage: "work", apps: ["video-edit"], ram: 32 });
    const gaming = valuesFromRequest({ budgetToman: 200e6, games: ["warzone"], resolution: "1440p", targetFps: 60, ram32: false });
    expect(parseHomeQuery(sp(homeHref(gaming)))).toMatchObject({ usage: "gaming", games: ["warzone"], res: "1440p", target: 60 });
  });

  it("infers the usage of API shapes", () => {
    expect(usageOf({ games: ["cs2"], apps: [] })).toBe("gaming");
    expect(usageOf({ games: [], apps: ["cad"] })).toBe("work");
    expect(usageOf({ usage: "daily", games: [], apps: [] })).toBe("daily");
  });

  it("/build parses a daily link without adding Warzone", () => {
    const q = BuildQuerySchema.parse(sp("/build?budget=200&usage=daily&games=&res=1080p&target=0&ram=16"));
    expect(q.usage).toBe("daily");
    expect(q.games).toEqual([]);
    expect(BuildQuerySchema.parse({ budget: "200", usage: "daily" }).games).toEqual([]);
  });
});

describe("custom build parts (parts=cpu:<id>,…)", () => {
  const full = {
    cpu: "cpu-1",
    cooler: "cool.2",
    motherboard: "mb_3",
    ram: "ram-4",
    gpu: "GPU-5",
    ssd: "ssd-6",
    psu: "psu-7",
    case: "case-8",
  };

  it("round-trips a full part set in a fixed category order", () => {
    const s = formatPartsParam(Object.fromEntries(Object.entries(full).reverse()));
    expect(s).toBe("cpu:cpu-1,cooler:cool.2,motherboard:mb_3,ram:ram-4,gpu:GPU-5,ssd:ssd-6,psu:psu-7,case:case-8");
    expect(parsePartsParam(s)).toEqual(full);
  });

  it("accepts a build without gpu (daily) and without cooler (box cooler)", () => {
    const { gpu: _g, cooler: _c, ...min } = full;
    void _g;
    void _c;
    expect(parsePartsParam(formatPartsParam(min))).toEqual(min);
  });

  it("missing -> undefined, malformed -> null", () => {
    expect(parsePartsParam(undefined)).toBeUndefined();
    expect(parsePartsParam("")).toBeUndefined();
    for (const bad of [
      "garbage",
      "cpu:a,motherboard:b,ram:c,ssd:d,psu:e", // case missing
      "cpu:a,motherboard:b,ram:c,ssd:d,psu:e,case:f,cpu:g", // duplicate
      "cpu:a,motherboard:b,ram:c,ssd:d,psu:e,case:f,fan:g", // unknown category
      "cpu:,motherboard:b,ram:c,ssd:d,psu:e,case:f", // empty id
      "cpu:a b,motherboard:b,ram:c,ssd:d,psu:e,case:f", // bad id
      ":a,motherboard:b,ram:c,ssd:d,psu:e,case:f",
      "cpu:a,motherboard:b,ram:c,ssd:d,psu:e,case:f,",
      `cpu:${"x".repeat(1300)}`,
    ]) {
      expect(parsePartsParam(bad), bad).toBeNull();
    }
    expect(parsePartsParam(["cpu:a,motherboard:b,ram:c,ssd:d,psu:e,case:f", "x"])).toEqual({
      cpu: "a", motherboard: "b", ram: "c", ssd: "d", psu: "e", case: "f",
    });
  });

  it("buildHref appends parts; the page schema reads them back", () => {
    const v = { ...base, usage: "gaming" as const, games: ["cs2", "warzone"] };
    const href = buildHref(v, full);
    expect(href).toBe(
      "/build?budget=200&games=cs2,warzone&res=1080p&target=0&ram=16" +
        "&parts=cpu:cpu-1,cooler:cool.2,motherboard:mb_3,ram:ram-4,gpu:GPU-5,ssd:ssd-6,psu:psu-7,case:case-8",
    );
    expect(buildHref(v, null)).toBe(buildHref(v));
    expect(buildHref(v, {})).toBe(buildHref(v));
    const parsed = BuildQuerySchema.parse(sp(href));
    expect(parsed.parts).toEqual(full);
    expect(BuildQuerySchema.parse(sp(buildHref(v))).parts).toBeUndefined();
    expect(BuildQuerySchema.parse(sp(`${buildHref(v)}&parts=garbage`)).parts).toBeNull();
  });

  it("partsMapOf turns a card's parts table into the map", () => {
    expect(
      partsMapOf([
        { category: "cpu", productId: "a" },
        { category: "motherboard", productId: "b" },
        { category: "weird", productId: "z" },
      ]),
    ).toEqual({ cpu: "a", motherboard: "b" });
  });

  it("only the motherboard has no swap button", () => {
    expect(isSwapCategory("motherboard")).toBe(false);
    expect(["cpu", "cooler", "ram", "gpu", "ssd", "psu", "case"].every(isSwapCategory)).toBe(true);
  });
});
