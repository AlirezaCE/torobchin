import { describe, expect, it } from "vitest";
import { parsePartsParam, savedBuildUrl } from "@/lib/build-query";

const request = {
  budgetToman: 200_000_000,
  games: ["warzone"],
  apps: [],
  resolution: "1080p" as const,
  ram32: false,
  ramGb: 16 as const,
  targetFps: null,
};

const parts = [
  { category: "cpu", productId: "cpu--amd--r5-5600" },
  { category: "motherboard", productId: "mb--b550" },
  { category: "ram", productId: "ram--ddr4-16" },
  { category: "gpu", productId: "gpu--generic--rtx-3050-8g--reference" },
  { category: "ssd", productId: "ssd--nvme-500" },
  { category: "psu", productId: "psu--550" },
  { category: "case", productId: "case--mid" },
];

describe("savedBuildUrl", () => {
  it("keeps the request and adds the card's parts", () => {
    const url = savedBuildUrl(request, parts);
    expect(url).not.toBeNull();
    expect(url).toMatch(/^\/build\?budget=200&games=warzone&res=1080p&target=0&ram=16&parts=/);
    const raw = new URL(url!, "http://x").searchParams.get("parts");
    expect(parsePartsParam(raw)).toEqual({
      cpu: "cpu--amd--r5-5600",
      motherboard: "mb--b550",
      ram: "ram--ddr4-16",
      gpu: "gpu--generic--rtx-3050-8g--reference",
      ssd: "ssd--nvme-500",
      psu: "psu--550",
      case: "case--mid",
    });
  });

  it("works for a daily build (no gpu)", () => {
    const daily = { ...request, usage: "daily" as const, games: [] };
    const url = savedBuildUrl(daily, parts.filter((p) => p.category !== "gpu"));
    expect(url).toMatch(/^\/build\?budget=200&usage=daily&games=&/);
    expect(url).not.toContain("gpu:");
  });

  it("returns null when a required part is missing", () => {
    expect(savedBuildUrl(request, parts.filter((p) => p.category !== "psu"))).toBeNull();
  });

  it("always starts with /build (old saved entries keep the same shape)", () => {
    expect(savedBuildUrl(request, parts)).toMatch(/^\/build(\?|$)/);
  });
});
