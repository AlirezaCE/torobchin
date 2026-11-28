import { describe, expect, it } from "vitest";
import { formatDeltaToman, formatMillions, formatSignedFa, formatToman, toFaDigits } from "@/lib/format";

describe("format", () => {
  it("formats toman with Persian digits and ٫ separators", () => {
    expect(formatToman(84290000)).toBe("۸۴٫۲۹۰٫۰۰۰ تومان");
  });

  it("formats whole millions", () => {
    expect(formatMillions(80000000)).toBe("۸۰ میلیون");
  });

  it("formats fractional millions", () => {
    expect(formatMillions(74800000)).toBe("۷۴٫۸ میلیون");
  });

  it("converts Latin digits to Persian (product names keep Latin digits in components)", () => {
    expect(toFaDigits("RTX 4060")).toBe("RTX ۴۰۶۰");
  });
});

describe("swap deltas", () => {
  it("signs numbers with Persian digits and a real minus", () => {
    expect(formatSignedFa(12)).toBe("+۱۲");
    expect(formatSignedFa(-5)).toBe("−۵");
    expect(formatSignedFa(0)).toBe("۰");
    expect(formatSignedFa(3.46, 1)).toBe("+۳٫۵");
    expect(formatSignedFa(-0.04, 1)).toBe("۰");
  });

  it("formats total-price changes in million / thousand toman", () => {
    expect(formatDeltaToman(12_000_000)).toBe("+۱۲ میلیون");
    expect(formatDeltaToman(-5_400_000)).toBe("−۵٫۴ میلیون");
    expect(formatDeltaToman(450_000)).toBe("+۴۵۰ هزار");
    expect(formatDeltaToman(-999_700)).toBe("−۱ میلیون");
    expect(formatDeltaToman(0)).toBeNull();
    expect(formatDeltaToman(-500)).toBeNull();
  });
});
