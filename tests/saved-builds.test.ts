import { describe, expect, it } from "vitest";
import {
  MAX_SAVED,
  addSaved,
  compareRows,
  createSnapshot,
  parseSaved,
  removeSaved,
  savedBuildId,
  serializeSaved,
  type SavedBuild,
} from "@/lib/saved-builds";
import type { BuildRequest, RecCard } from "@/lib/view-types";

const request: BuildRequest = {
  budgetToman: 300_000_000,
  usage: "gaming",
  games: ["cs2", "warzone"],
  apps: [],
  resolution: "1080p",
  ram32: false,
  ramGb: 16,
  targetFps: null,
};

function part(category: string, productId: string, priceToman: number, extra: Partial<RecCard["parts"][number]> = {}) {
  return {
    category,
    productId,
    name: `${category.toUpperCase()} ${productId}`,
    shopName: "shop",
    shopCity: "تهران",
    priceToman,
    url: `https://torob.com/p/${productId}`,
    warranty: null,
    isEstimated: false,
    lengthEstimated: false,
    ...extra,
  };
}

function card(overrides: Partial<RecCard> = {}): RecCard {
  return {
    id: "value",
    badges: ["value"],
    totalToman: 120_000_000,
    score: 100,
    fpsPerMillion: 1,
    limiter: "gpu",
    perGame: [
      { gameId: "cs2", nameFa: "کانتر استرایک ۲", fps: 208.4, low: 180, high: 230, limiter: "cpu", vramShort: false },
      { gameId: "warzone", nameFa: "وارزون", fps: 96.6, low: 80, high: 110, limiter: "gpu", vramShort: false, approx: true },
    ],
    gpuName: "RTX 4060",
    cpuName: "Ryzen 5 7600",
    parts: [
      part("gpu", "g1", 40_000_000, { offerTitle: "  کارت گرافیک RTX 4060 گیگابایت  " }),
      part("cpu", "c1", 20_000_000),
      part("ram", "r1", 5_000_000),
    ],
    compat: [],
    explanation: "",
    facts: {},
    extraToman: null,
    gainPct: null,
    specs: { ram: { type: "DDR5", capacityGb: 16 }, storage: { type: "NVMe", capacityGb: 1000 }, cpu: "Ryzen 5 7600", gpu: "RTX 4060" },
    ...overrides,
  };
}

const NOW = new Date("2026-11-28T10:00:00Z");

function snap(c: RecCard = card(), req: BuildRequest = request, url = "/build?budget=300&games=cs2,warzone"): SavedBuild {
  return createSnapshot({ card: c, request: req, title: "به‌صرفه‌ترین", summary: "سیستم ۳۰۰ میلیونی", url, now: NOW });
}

describe("createSnapshot", () => {
  it("copies what the card showed", () => {
    const s = snap();
    expect(s.savedAt).toBe(NOW.toISOString());
    expect(s.url).toBe("/build?budget=300&games=cs2,warzone");
    expect(s.badge).toBe("value");
    expect(s.totalToman).toBe(120_000_000);
    expect(s.specs.map((r) => r.key)).toEqual(["ram", "storage", "cpu", "gpu"]);
    expect(s.specs[1].value).toBe("NVMe • ۱ ترابایت");
    expect(s.perGame).toEqual([
      { gameId: "cs2", nameFa: "کانتر استرایک ۲", fps: 208, approx: false },
      { gameId: "warzone", nameFa: "وارزون", fps: 97, approx: true },
    ]);
    // the shop's listing title wins over the product name, trimmed
    expect(s.parts[0]).toEqual({
      category: "gpu",
      name: "کارت گرافیک RTX 4060 گیگابایت",
      productId: "g1",
      priceToman: 40_000_000,
      url: "https://torob.com/p/g1",
    });
    expect(s.parts[1].name).toBe("CPU c1");
  });

  it("keeps app levels and drops workload lines in daily mode", () => {
    const work = snap(
      card({
        scoreKind: "index",
        perGame: [],
        perApp: [{ appId: "premiere", nameFa: "پریمیر", score: 71.6, level: { id: "suitable", nameFa: "مناسب" }, limiter: "gpu", checks: [] }],
      }),
    );
    expect(work.perApp).toEqual([{ appId: "premiere", nameFa: "پریمیر", levelId: "suitable", levelFa: "مناسب", score: 72 }]);
    const daily = snap(card({ scoreKind: "daily", specs: { ...card().specs!, gpu: null } }));
    expect(daily.perGame).toEqual([]);
    expect(daily.specs[3].value).toContain("ندارد");
  });
});

describe("savedBuildId", () => {
  it("is stable for the same parts and request, whatever the order", () => {
    const a = savedBuildId(["g1", "c1", "r1"], request);
    const b = savedBuildId(["r1", "g1", "c1"], { ...request, games: ["warzone", "cs2"], targetFps: null });
    expect(a).toBe(b);
    expect(a).toMatch(/^b[0-9a-f]{16}$/);
    expect(snap().id).toBe(a);
  });

  it("changes with the parts or the request", () => {
    const a = savedBuildId(["g1", "c1"], request);
    expect(savedBuildId(["g2", "c1"], request)).not.toBe(a);
    expect(savedBuildId(["g1", "c1"], { ...request, budgetToman: 310_000_000 })).not.toBe(a);
    expect(savedBuildId(["g1", "c1"], { ...request, resolution: "1440p" })).not.toBe(a);
  });
});

describe("addSaved / removeSaved", () => {
  const make = (i: number): SavedBuild => ({ ...snap(), id: `b${i}`, savedAt: new Date(NOW.getTime() + i * 1000).toISOString() });

  it("puts the newest first and moves a re-saved build to the top", () => {
    let list: SavedBuild[] = [];
    list = addSaved(list, make(1));
    list = addSaved(list, make(2));
    list = addSaved(list, make(1));
    expect(list.map((b) => b.id)).toEqual(["b1", "b2"]);
  });

  it(`keeps at most ${MAX_SAVED}, evicting the oldest`, () => {
    let list: SavedBuild[] = [];
    for (let i = 1; i <= MAX_SAVED + 3; i++) list = addSaved(list, make(i));
    expect(list).toHaveLength(MAX_SAVED);
    expect(list[0].id).toBe(`b${MAX_SAVED + 3}`);
    expect(list.at(-1)!.id).toBe("b4");
  });

  it("removes by id", () => {
    const list = [make(1), make(2)];
    expect(removeSaved(list, "b1").map((b) => b.id)).toEqual(["b2"]);
  });
});

describe("parseSaved", () => {
  it("round-trips a serialized list", () => {
    const list = [snap()];
    expect(parseSaved(serializeSaved(list))).toEqual(list);
  });

  it("returns [] for missing, corrupted or wrongly shaped JSON", () => {
    expect(parseSaved(null)).toEqual([]);
    expect(parseSaved("")).toEqual([]);
    expect(parseSaved("{not json")).toEqual([]);
    expect(parseSaved('{"id":"x"}')).toEqual([]);
    expect(parseSaved("42")).toEqual([]);
  });

  it("skips bad entries and keeps good ones", () => {
    const good = snap();
    const raw = JSON.stringify([
      null,
      { ...good, id: "evil", url: "javascript:alert(1)" },
      { ...good, id: "ext", url: "https://evil.example/build" },
      { ...good, id: "nofps", perGame: [{ gameId: "x" }] },
      good,
      good, // duplicate id
    ]);
    expect(parseSaved(raw)).toEqual([good]);
  });
});

describe("compareRows", () => {
  const a = snap();
  const b = snap(
    card({
      id: "best",
      totalToman: 150_000_000,
      perGame: [{ gameId: "cs2", nameFa: "کانتر استرایک ۲", fps: 260, low: 1, high: 1, limiter: "gpu", vramShort: false }],
      perApp: [{ appId: "premiere", nameFa: "پریمیر", score: 80, level: { id: "pro", nameFa: "حرفه‌ای" }, limiter: "gpu", checks: [] }],
      parts: [part("gpu", "g2", 60_000_000), part("cpu", "c1", 20_000_000), part("ssd", "s1", 4_000_000)],
    }),
  );

  const rows = compareRows([a, b]);
  const byKey = Object.fromEntries(rows.map((r) => [r.key, r]));

  it("unions game, app and part rows with «—» (null) where missing", () => {
    expect(rows.map((r) => r.key)).toEqual([
      "total",
      "spec:cpu",
      "spec:gpu",
      "spec:ram",
      "spec:storage",
      "game:cs2",
      "game:warzone",
      "app:premiere",
      "part:cpu",
      "part:gpu",
      "part:ram",
      "part:ssd",
    ]);
    expect(byKey["game:warzone"].cells[1]).toBeNull();
    expect(byKey["game:warzone"].cells[0]).toEqual({ text: "۹۷ فریم", sub: "تقریبی" });
    expect(byKey["app:premiere"].cells).toEqual([null, { text: "حرفه‌ای" }]);
    expect(byKey["part:ram"].cells[1]).toBeNull();
    expect(byKey["part:ssd"].cells[0]).toBeNull();
  });

  it("marks the cheapest price; equal prices and single values get no marker", () => {
    expect(byKey.total.lowest).toEqual([0]);
    expect(byKey["part:gpu"].lowest).toEqual([0]);
    expect(byKey["part:gpu"].cells[1]).toEqual({ text: "۶۰٫۰۰۰٫۰۰۰ تومان", sub: "GPU g2" });
    expect(byKey["part:cpu"].lowest).toEqual([]);
    expect(byKey["part:ssd"].lowest).toEqual([]);
    expect(byKey["game:cs2"].lowest).toEqual([]);
  });

  it("works for three builds", () => {
    const c = { ...a, id: "third", totalToman: 100_000_000 };
    expect(compareRows([a, b, c])[0].lowest).toEqual([2]);
  });
});
