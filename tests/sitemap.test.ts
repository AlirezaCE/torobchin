import { describe, expect, it } from "vitest";
import { buildSitemap, staticSitemap } from "@/lib/sitemap";
import { CATEGORY_VALUES } from "@/lib/view-types";

const BASE = "https://example.test";
const NOW = new Date("2026-11-28T00:00:00Z");

describe("sitemap", () => {
  it("static part: home, /upgrade, /about and every category list", () => {
    const urls = staticSitemap(BASE, NOW).map((e) => e.url);
    expect(urls).toEqual([
      `${BASE}/`,
      `${BASE}/upgrade`,
      `${BASE}/about`,
      ...CATEGORY_VALUES.map((c) => `${BASE}/parts/${c}`),
    ]);
  });

  it("falls back to the static entries when the backend fails", async () => {
    const entries = await buildSitemap(BASE, async () => {
      throw new Error("backend down");
    }, { now: NOW });
    expect(entries).toEqual(staticSitemap(BASE, NOW));
  });

  it("adds /part/<id> for every product over all pages, encoded and de-duplicated", async () => {
    const calls: string[] = [];
    const entries = await buildSitemap(
      BASE,
      async (category, page) => {
        calls.push(`${category}:${page}`);
        if (category === "gpu") return page === 1 ? { items: [{ id: "gpu--a" }], pages: 2 } : { items: [{ id: "gpu--b c" }], pages: 2 };
        if (category === "cpu") throw new Error("only this category fails");
        if (category === "ram") return { items: [{ id: "gpu--a" }], pages: 1 }; // duplicate id
        return { items: [], pages: 1 };
      },
      { now: NOW },
    );
    const parts = entries.map((e) => e.url).filter((u) => u.includes("/part/"));
    expect(parts).toEqual([`${BASE}/part/gpu--a`, `${BASE}/part/gpu--b%20c`]);
    expect(calls).toContain("gpu:2");
    expect(entries.length).toBe(staticSitemap(BASE, NOW).length + 2);
  });
});
