import { describe, expect, it } from "vitest";
import { invalidDetail, invalidMessage } from "@/lib/invalid-reason";

describe("invalidDetail", () => {
  it("reads reason and part", () => {
    expect(invalidDetail({ error: "invalid", reason: "unpriced", part: "gpu" })).toEqual({ reason: "unpriced", part: "gpu" });
  });
  it("older backends / junk -> nulls", () => {
    expect(invalidDetail({ error: "invalid" })).toEqual({ reason: null, part: null });
    expect(invalidDetail({ reason: "nope", part: "toaster" })).toEqual({ reason: null, part: null });
    expect(invalidDetail(null)).toEqual({ reason: null, part: null });
    expect(invalidDetail("x")).toEqual({ reason: null, part: null });
  });
});

describe("invalidMessage", () => {
  it("names the part when known", () => {
    expect(invalidMessage("unpriced", "gpu")).toBe("قطعهٔ کارت گرافیک دیگر قیمت ندارد");
    expect(invalidMessage("unknown", "ssd")).toContain("حافظه SSD");
  });
  it("incompatible cpu/ram -> the board", () => {
    expect(invalidMessage("incompatible", "ram")).toBe("رم با مادربرد فعلی سازگار نیست");
    expect(invalidMessage("incompatible", "cpu")).toContain("با مادربرد فعلی سازگار نیست");
    expect(invalidMessage("incompatible", "psu")).toContain("با بقیهٔ قطعه‌ها سازگار نیست");
  });
  it("a reason without a part, and every reason has text", () => {
    expect(invalidMessage("unpriced", null)).toBe("قطعهٔ انتخابی دیگر قیمت ندارد");
    for (const r of ["unknown", "unpriced", "unusable", "missing", "below-limits", "incompatible"] as const) {
      expect(invalidMessage(r, null)).toBeTruthy();
      expect(invalidMessage(r, "case")).toBeTruthy();
    }
    expect(invalidMessage(null, "gpu")).toBeNull();
  });
});
