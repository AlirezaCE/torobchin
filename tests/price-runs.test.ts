import { describe, expect, it } from "vitest";
import {
  coveragePercent,
  exitLabel,
  formatDuration,
  formatPriceAge,
  formatTehran,
  pageOffsets,
  parseRunsOffset,
  triggerLabel,
} from "@/lib/price-runs";

describe("price runs formatting", () => {
  it("duration", () => {
    const s = "2026-11-28T10:00:00Z";
    expect(formatDuration(s, "2026-11-28T10:00:45Z")).toBe("۴۵ ثانیه");
    expect(formatDuration(s, "2026-11-28T10:04:12Z")).toBe("۴ دقیقه و ۱۲ ثانیه");
    expect(formatDuration(s, "2026-11-28T10:05:00Z")).toBe("۵ دقیقه");
    expect(formatDuration(s, "2026-11-28T12:05:00Z")).toBe("۲ ساعت و ۵ دقیقه");
    expect(formatDuration(s, null)).toBe("—");
    expect(formatDuration(s, null, true)).toBe("در حال اجرا");
    expect(formatDuration(s, "2026-11-28T09:00:00Z")).toBe("—");
  });

  it("Tehran time (UTC+3:30) with a Jalali date", () => {
    const text = formatTehran("2026-11-28T10:00:00Z");
    expect(text).toContain("۱۳:۳۰");
    expect(text).toContain("۱۴۰۵");
  });

  it("price age", () => {
    expect(formatPriceAge(0.2)).toBe("کمتر از یک ساعت پیش");
    expect(formatPriceAge(20.7)).toBe("۲۰ ساعت پیش");
    expect(formatPriceAge(72)).toBe("۳ روز پیش");
    expect(formatPriceAge(null)).toBe("قیمت معتبری وجود ندارد");
  });

  it("coverage never rounds up to 100", () => {
    expect(coveragePercent(0.996)).toBe(99);
    expect(coveragePercent(0.75)).toBe(75);
    expect(coveragePercent(2)).toBe(100);
    expect(coveragePercent(-1)).toBe(0);
  });

  it("labels", () => {
    expect(triggerLabel("scheduled")).toBe("زمان‌بندی‌شده");
    expect(triggerLabel("weird")).toBe("weird");
    expect(exitLabel({ exitCode: 0, running: false })).toBe("موفق (۰)");
    expect(exitLabel({ exitCode: 4, running: false })).toContain("(۴)");
    expect(exitLabel({ exitCode: null, running: true })).toBe("در حال اجرا");
    expect(exitLabel({ exitCode: 99, running: false })).toBe("نامشخص (۹۹)");
  });

  it("paging", () => {
    expect(pageOffsets(0, 10, 25)).toEqual({ newer: null, older: 10 });
    expect(pageOffsets(10, 10, 25)).toEqual({ newer: 0, older: 20 });
    expect(pageOffsets(20, 10, 25)).toEqual({ newer: 10, older: null });
    expect(pageOffsets(0, 10, 3)).toEqual({ newer: null, older: null });
  });

  it("?runs= is a safe page start", () => {
    expect(parseRunsOffset("20")).toBe(20);
    expect(parseRunsOffset("25")).toBe(20);
    expect(parseRunsOffset("-5")).toBe(0);
    expect(parseRunsOffset("abc")).toBe(0);
    expect(parseRunsOffset(undefined)).toBe(0);
    expect(parseRunsOffset(["30", "40"])).toBe(30);
  });
});
