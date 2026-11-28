import { describe, expect, it } from "vitest";
import { buildChart, jalaliShort, millionsLabel, niceTicks, paddedDomain } from "@/lib/price-chart";

const series = (prices: number[]) =>
  prices.map((p, i) => ({ date: `2026-11-${String(i + 1).padStart(2, "0")}`, minPrice: p }));

describe("paddedDomain", () => {
  it("pads around the data instead of starting at zero", () => {
    const [lo, hi] = paddedDomain(21_000_000, 22_000_000);
    expect(lo).toBeLessThan(21_000_000);
    expect(lo).toBeGreaterThan(15_000_000);
    expect(hi).toBeGreaterThan(22_000_000);
  });

  it("gives a flat series some room", () => {
    const [lo, hi] = paddedDomain(5_000_000, 5_000_000);
    expect(lo).toBeLessThan(5_000_000);
    expect(hi).toBeGreaterThan(5_000_000);
  });

  it("never goes below zero", () => {
    expect(paddedDomain(100, 5_000_000)[0]).toBe(0);
  });
});

describe("niceTicks", () => {
  it("returns 3-5 ascending ticks inside the domain, all multiples of the step", () => {
    for (const [lo, hi] of [
      [20_400_000, 22_300_000],
      [0, 1_000_000],
      [123_456, 125_000],
      [99_000_000, 340_000_000],
    ]) {
      const { ticks, step } = niceTicks(lo, hi);
      expect(ticks.length).toBeGreaterThanOrEqual(3);
      expect(ticks.length).toBeLessThanOrEqual(5);
      expect([...ticks].sort((a, b) => a - b)).toEqual(ticks);
      for (const t of ticks) {
        expect(t).toBeGreaterThanOrEqual(lo - 1e-6);
        expect(t).toBeLessThanOrEqual(hi + 1e-6);
        expect(Math.abs(t / step - Math.round(t / step))).toBeLessThan(1e-6);
      }
    }
  });

  it("an empty range gives one tick", () => {
    expect(niceTicks(5, 5).ticks).toEqual([5]);
  });
});

describe("millionsLabel", () => {
  it("uses just enough decimals for the step", () => {
    expect(millionsLabel(21_400_000, 200_000)).toBe("۲۱٫۴");
    expect(millionsLabel(22_000_000, 1_000_000)).toBe("۲۲");
    expect(millionsLabel(21_450_000, 50_000)).toBe("۲۱٫۴۵");
  });
});

describe("jalaliShort", () => {
  it("is Persian text for a valid date and never throws on a bad one", () => {
    expect(jalaliShort("2026-11-28")).toMatch(/[۰-۹]/);
    expect(typeof jalaliShort("not-a-date")).toBe("string");
  });
});

describe("buildChart", () => {
  it("needs at least two points", () => {
    expect(buildChart([], 300, 160)).toBeNull();
    expect(buildChart(series([1_000_000]), 300, 160)).toBeNull();
  });

  it("higher prices are drawn higher (smaller y) and every point is inside the plot", () => {
    const g = buildChart(series([20_000_000, 21_000_000, 20_500_000, 22_000_000]), 640, 200)!;
    expect(g.points[3].y).toBeLessThan(g.points[0].y);
    for (const p of g.points) {
      expect(p.x).toBeGreaterThanOrEqual(g.plot.left);
      expect(p.x).toBeLessThanOrEqual(g.plot.right);
      expect(p.y).toBeGreaterThanOrEqual(g.plot.top);
      expect(p.y).toBeLessThanOrEqual(g.plot.bottom);
    }
    expect(g.min).toBe(20_000_000);
    expect(g.max).toBe(22_000_000);
    expect(g.domain[0]).toBeGreaterThan(0);
  });

  it("orders points by date and spaces them by time", () => {
    const g = buildChart(
      [
        { date: "2026-11-10", minPrice: 1_000_000 },
        { date: "2026-11-01", minPrice: 2_000_000 },
        { date: "2026-11-02", minPrice: 2_000_000 },
      ],
      300,
      160,
    )!;
    expect(g.points.map((p) => p.date)).toEqual(["2026-11-01", "2026-11-02", "2026-11-10"]);
    expect(g.points[1].x - g.points[0].x).toBeLessThan(g.points[2].x - g.points[1].x);
  });

  it("x labels include the first and last date, at most four", () => {
    const g = buildChart(series(Array.from({ length: 30 }, (_, i) => 20_000_000 + i * 10_000)), 640, 200)!;
    expect(g.xLabels.length).toBe(4);
    expect(g.xLabels[0].date).toBe("2026-11-01");
    expect(g.xLabels[3].date).toBe("2026-11-30");
    const two = buildChart(series([1_000_000, 2_000_000]), 300, 160)!;
    expect(two.xLabels.length).toBe(2);
  });

  it("a flat series still draws", () => {
    const g = buildChart(series([5_000_000, 5_000_000, 5_000_000]), 300, 160)!;
    expect(new Set(g.points.map((p) => p.y)).size).toBe(1);
    expect(g.ticks.length).toBeGreaterThanOrEqual(1);
  });
});
