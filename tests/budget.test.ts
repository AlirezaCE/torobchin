import { describe, expect, it } from "vitest";
import {
  BUDGET_DEFAULT_M,
  BUDGET_MAX_M,
  BUDGET_MIN_M,
  BUDGET_SLIDER_MAX_POS,
  budgetFromSliderPos,
  clampBudgetM,
  sliderPosFromBudget,
} from "@/lib/budget";
import { DEFAULT_VALUES, homeHref, parseHomeQuery } from "@/lib/build-query";

describe("budget scale (calibrated on real prices, 2026-11-24)", () => {
  it("starts at 150, defaults to 200 and reaches 1000", () => {
    expect(BUDGET_MIN_M).toBe(150);
    expect(BUDGET_DEFAULT_M).toBe(200);
    expect(BUDGET_MAX_M).toBe(1000);
    expect(DEFAULT_VALUES.budgetM).toBe(BUDGET_DEFAULT_M);
  });

  it("clampBudgetM rounds into the range and leaves NaN alone", () => {
    expect(clampBudgetM(10, BUDGET_MIN_M, BUDGET_MAX_M)).toBe(150);
    expect(clampBudgetM(203.6, BUDGET_MIN_M, BUDGET_MAX_M)).toBe(204);
    expect(clampBudgetM(5000, BUDGET_MIN_M, BUDGET_MAX_M)).toBe(1000);
    expect(clampBudgetM(NaN, BUDGET_MIN_M, BUDGET_MAX_M)).toBeNaN();
  });

  it("the home form round-trips its own links", () => {
    const values = { ...DEFAULT_VALUES, budgetM: 350, usage: "work" as const, apps: ["design"] };
    expect(parseHomeQuery(Object.fromEntries(new URL(`http://x/${homeHref(values)}`).searchParams))).toEqual(values);
  });

  it("clamps an old low-budget link and falls back for a missing or garbage budget", () => {
    expect(parseHomeQuery(Object.fromEntries(new URL("http://x/?budget=80&games=warzone").searchParams)).budgetM).toBe(150);
    expect(parseHomeQuery(Object.fromEntries(new URL("http://x/?budget=99999&games=warzone").searchParams)).budgetM).toBe(1000);
    expect(parseHomeQuery(Object.fromEntries(new URL("http://x/?games=warzone").searchParams)).budgetM).toBe(BUDGET_DEFAULT_M);
    expect(parseHomeQuery(Object.fromEntries(new URL("http://x/?budget=abc&games=warzone").searchParams)).budgetM).toBe(BUDGET_DEFAULT_M);
  });
});

describe("non-linear budget slider mapping", () => {
  it("puts 150–400M on the first 62.5% of the track", () => {
    expect(budgetFromSliderPos(0)).toBe(BUDGET_MIN_M);
    expect(budgetFromSliderPos(BUDGET_SLIDER_MAX_POS)).toBe(BUDGET_MAX_M);
    expect(sliderPosFromBudget(400) / BUDGET_SLIDER_MAX_POS).toBeCloseTo(0.625);
    expect(budgetFromSliderPos(1)).toBe(155); // 5M steps below 400
    expect(budgetFromSliderPos(51)).toBe(420); // 20M steps above 400
  });

  it("round-trips every position and every grid budget", () => {
    for (let p = 0; p <= BUDGET_SLIDER_MAX_POS; p++) {
      const m = budgetFromSliderPos(p);
      expect(m).toBeGreaterThanOrEqual(BUDGET_MIN_M);
      expect(m).toBeLessThanOrEqual(BUDGET_MAX_M);
      expect(sliderPosFromBudget(m)).toBe(p);
    }
    for (const m of [150, 200, 300, 350, 400, 500, 1000]) {
      expect(budgetFromSliderPos(sliderPosFromBudget(m))).toBe(m);
    }
  });

  it("is monotonic and handles off-grid and out-of-range budgets", () => {
    for (let p = 1; p <= BUDGET_SLIDER_MAX_POS; p++) {
      expect(budgetFromSliderPos(p)).toBeGreaterThan(budgetFromSliderPos(p - 1));
    }
    expect(budgetFromSliderPos(sliderPosFromBudget(203))).toBe(205); // nearest 5M step
    expect(budgetFromSliderPos(sliderPosFromBudget(437))).toBe(440); // nearest 20M step
    expect(sliderPosFromBudget(10)).toBe(0);
    expect(sliderPosFromBudget(99999)).toBe(BUDGET_SLIDER_MAX_POS);
    expect(sliderPosFromBudget(NaN)).toBe(sliderPosFromBudget(BUDGET_DEFAULT_M));
    expect(budgetFromSliderPos(-3)).toBe(BUDGET_MIN_M);
    expect(budgetFromSliderPos(999)).toBe(BUDGET_MAX_M);
  });
});
