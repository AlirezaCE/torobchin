import { describe, expect, it } from "vitest";
import { DEFAULT_VALUES, type FormValues } from "@/lib/build-query";
import { lastSearchSummary, parseLastSearch, sameSearch, serializeLastSearch } from "@/lib/last-search";

const gaming: FormValues = { ...DEFAULT_VALUES, budgetM: 300, usage: "gaming", games: ["warzone", "cs2"], res: "1440p", target: 144, ram: 32 };

describe("last search", () => {
  it("round-trips the form values", () => {
    expect(parseLastSearch(serializeLastSearch(gaming))).toEqual(gaming);
    const work: FormValues = { ...DEFAULT_VALUES, budgetM: 250, usage: "work", apps: ["video-edit"] };
    expect(parseLastSearch(serializeLastSearch(work))).toEqual(work);
    const daily: FormValues = { ...DEFAULT_VALUES, budgetM: 160, usage: "daily" };
    expect(parseLastSearch(serializeLastSearch(daily))).toEqual(daily);
  });

  it("corrupt / foreign / unsubmittable storage -> null", () => {
    expect(parseLastSearch(null)).toBeNull();
    expect(parseLastSearch("{x")).toBeNull();
    expect(parseLastSearch('{"q":5}')).toBeNull();
    expect(parseLastSearch('{"q":"budget=200&usage=gaming&games="}')).toBeNull();
    expect(parseLastSearch(JSON.stringify({ q: "x".repeat(700) }))).toBeNull();
  });

  it("sameSearch ignores list order", () => {
    expect(sameSearch(gaming, { ...gaming, games: ["cs2", "warzone"] })).toBe(true);
    expect(sameSearch(gaming, { ...gaming, budgetM: 310 })).toBe(false);
  });

  it("summary uses names, falls back to ids", () => {
    expect(lastSearchSummary(gaming, { warzone: "وارزون" })).toBe("۳۰۰ میلیون • وارزون، cs2 • 1440p");
    expect(lastSearchSummary({ ...DEFAULT_VALUES, budgetM: 160, usage: "daily" }, {})).toBe("۱۶۰ میلیون • کارهای روزمره");
  });
});
