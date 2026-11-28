import { describe, expect, it } from "vitest";
import { parseCompareParam, parsePartsParam } from "@/lib/build-query";
import { parseBuildLink } from "@/lib/build-link";
import {
  REPRICE_TTL_MS,
  goneText,
  needsCheck,
  parseRepriceCache,
  plainBuildHref,
  putRepriceCache,
  repriceInputOf,
  savedCompareHref,
  todayColumn,
  todayText,
  type RepriceResult,
} from "@/lib/reprice";
import { compareRows, type SavedBuild } from "@/lib/saved-builds";

const PARTS = [
  { category: "cpu", name: "c", productId: "cpu--a", priceToman: 10_000_000, url: "u" },
  { category: "motherboard", name: "m", productId: "motherboard--a", priceToman: 5_000_000, url: "u" },
  { category: "ram", name: "r", productId: "ram--a", priceToman: 3_000_000, url: "u" },
  { category: "ssd", name: "s", productId: "ssd--a", priceToman: 2_000_000, url: "u" },
  { category: "psu", name: "p", productId: "psu--a", priceToman: 2_000_000, url: "u" },
  { category: "case", name: "k", productId: "case--a", priceToman: 2_000_000, url: "u" },
];

const build = (id: string, extra: Partial<SavedBuild> = {}): SavedBuild => ({
  id,
  savedAt: "2026-11-28T10:00:00.000Z",
  url: "/build?budget=200&games=warzone&res=1080p&target=0&ram=16",
  badge: "value",
  title: "t",
  summary: "s",
  totalToman: 24_000_000,
  specs: [],
  perGame: [],
  perApp: [],
  parts: PARTS,
  ...extra,
});

describe("repriceInputOf", () => {
  it("old entries without parts= in the URL use the stored product ids", () => {
    const input = repriceInputOf(build("a"));
    expect(input?.request.budgetToman).toBe(200_000_000);
    expect(input?.request.games).toEqual(["warzone"]);
    expect(input?.parts).toMatchObject({ cpu: "cpu--a", case: "case--a" });
  });

  it("new entries (parts= in the URL) work the same", () => {
    const url = "/build?budget=200&games=warzone&res=1080p&target=0&ram=16&parts=cpu:cpu--a";
    expect(repriceInputOf(build("a", { url }))?.parts.cpu).toBe("cpu--a");
  });

  it("nothing to send when a required part is missing or the URL is unreadable", () => {
    expect(repriceInputOf(build("a", { parts: PARTS.slice(0, 3) }))).toBeNull();
    expect(repriceInputOf(build("a", { url: "/build?budget=abc" }))).toBeNull();
    expect(repriceInputOf(build("a", { parts: [...PARTS.slice(0, 5), { ...PARTS[5], productId: "bad id!" }] }))).toBeNull();
  });
});

describe("todayText", () => {
  it("cheaper / pricier / unchanged", () => {
    expect(todayText(24_000_000, 18_000_000)).toMatchObject({
      tone: "cheaper",
      text: "امروز: ۱۸٫۰۰۰٫۰۰۰ تومان — ۶ میلیون ارزان‌تر از روز ذخیره",
    });
    expect(todayText(24_000_000, 24_450_000)).toMatchObject({
      tone: "pricier",
      delta: "۴۵۰ هزار تومان گران‌تر از روز ذخیره",
    });
    expect(todayText(24_000_000, 24_000_500)).toMatchObject({ tone: "same", delta: "بدون تغییر" });
  });
});

describe("goneText", () => {
  it("unpriced / unknown name the part, other reasons are generic", () => {
    expect(goneText({ kind: "gone", at: 1, reason: "unpriced", part: "gpu" })).toBe("قطعهٔ کارت گرافیک دیگر قیمت ندارد");
    expect(goneText({ kind: "gone", at: 1, reason: "unknown", part: "cpu" })).toContain("پردازنده");
    expect(goneText({ kind: "gone", at: 1, reason: "incompatible", part: "cpu" })).toContain("سازگار");
    expect(goneText({ kind: "gone", at: 1, reason: null, part: null })).toContain("سازگار");
  });
});

describe("plainBuildHref", () => {
  it("is the recommender URL without parts", () => {
    const url = "/build?budget=200&games=warzone&res=1080p&target=0&ram=16&parts=cpu:cpu--a";
    expect(plainBuildHref(build("a", { url }))).toBe("/build?budget=200&games=warzone&res=1080p&target=0&ram=16");
  });
});

describe("session cache", () => {
  const ok = (at: number): RepriceResult => ({ kind: "ok", at, totalToman: 1 });
  it("keeps fresh results and drops results older than 10 minutes", () => {
    const now = 1_000_000_000;
    let raw = putRepriceCache(null, "old", ok(now - REPRICE_TTL_MS - 1), now - REPRICE_TTL_MS - 1);
    raw = putRepriceCache(raw, "new", ok(now - 1000), now - 1000);
    const cache = parseRepriceCache(raw, now);
    expect(Object.keys(cache)).toEqual(["new"]);
  });
  it("junk -> empty", () => {
    expect(parseRepriceCache("{x")).toEqual({});
    expect(parseRepriceCache("[1]")).toEqual({});
    expect(parseRepriceCache(JSON.stringify({ a: { kind: "ok", at: Date.now() } }))).toEqual({});
  });
  it("needsCheck skips cached and un-repriceable builds", () => {
    const builds = [build("a"), build("b"), build("c", { parts: [] })];
    expect(needsCheck(builds, { a: ok(1) }).map((b) => b.id)).toEqual(["b"]);
  });
});

describe("saved compare link", () => {
  it("round-trips through /compare?b=… (parts included)", () => {
    const href = savedCompareHref([build("a"), build("b", { url: "/build?budget=300&games=cs2&res=1440p&target=144&ram=32" })]);
    expect(href).toMatch(/^\/compare\?b=.+&b=.+$/);
    const sp = new URL(href as string, "http://x").searchParams;
    const queries = parseCompareParam(sp.getAll("b"));
    expect(queries).toHaveLength(2);
    const q1 = parseBuildLink(queries[0]);
    const q2 = parseBuildLink(queries[1]);
    expect(q1?.budget).toBe(200);
    expect(q1?.parts).toMatchObject({ cpu: "cpu--a" });
    expect(q2?.budget).toBe(300);
    expect(q2?.res).toBe("1440p");
    expect(q2?.target).toBe(144);
    expect(q2?.ram).toBe(32);
    expect(parsePartsParam("cpu:cpu--a")).toBeNull(); // sanity: partial maps are not valid parts=
  });

  it("2-3 builds only", () => {
    expect(savedCompareHref([build("a")])).toBeNull();
    expect(savedCompareHref([build("a"), build("b"), build("c"), build("d")])).toBeNull();
    expect(savedCompareHref([build("a"), build("b", { parts: [] })])).toBeNull();
  });
});

describe("compareRows with today / failed columns", () => {
  it("adds the today row and marks the cheapest", () => {
    const a = build("a");
    const b = build("b", { totalToman: 30_000_000 });
    const today = [
      todayColumn(a, { kind: "ok", at: 1, totalToman: 25_000_000 }),
      todayColumn(b, { kind: "ok", at: 1, totalToman: 20_000_000 }),
    ];
    const rows = compareRows([a, b], today);
    expect(rows[0].label).toBe("قیمت روز ذخیره");
    const row = rows.find((r) => r.key === "today");
    expect(row?.cells.map((c) => c?.text)).toEqual(["۲۵٫۰۰۰٫۰۰۰ تومان", "۲۰٫۰۰۰٫۰۰۰ تومان"]);
    expect(row?.lowest).toEqual([1]);
  });

  it("no today row when nothing is re-priced", () => {
    const rows = compareRows([build("a"), build("b")], [null, null]);
    expect(rows.find((r) => r.key === "today")).toBeUndefined();
    expect(rows[0].label).toBe("قیمت کل");
  });

  it("a null (failed) column renders as dashes", () => {
    const rows = compareRows([build("a"), null]);
    expect(rows[0].cells[1]).toBeNull();
    expect(rows.find((r) => r.key === "part:cpu")?.cells[1]).toBeNull();
  });
});
