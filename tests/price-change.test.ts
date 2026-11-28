import { describe, expect, it } from "vitest";
import { change30View, priceChangeView } from "@/lib/price-change";

describe("priceChangeView (part page)", () => {
  it("prefers the 30-day change", () => {
    const v = priceChangeView({ d30: { fromToman: 100, pct: -4.2 }, d7: { fromToman: 100, pct: 9 } });
    expect(v?.tone).toBe("cheaper");
    expect(v?.days).toBe(30);
    expect(v?.text).toBe("۴٫۲٪ ارزان‌تر از ۳۰ روز پیش");
  });

  it("falls back to the 7-day change when there is no 30-day one", () => {
    const v = priceChangeView({ d30: null, d7: { fromToman: 100, pct: 3 } });
    expect(v?.tone).toBe("pricier");
    expect(v?.days).toBe(7);
    expect(v?.text).toBe("۳٪ گران‌تر از ۷ روز پیش");
  });

  it("shows nothing for missing data or a change under 1%", () => {
    expect(priceChangeView(null)).toBeNull();
    expect(priceChangeView(undefined)).toBeNull();
    expect(priceChangeView({ d30: null, d7: null })).toBeNull();
    expect(priceChangeView({ d30: { fromToman: 1, pct: 0.9 }, d7: null })).toBeNull();
    expect(priceChangeView({ d30: { fromToman: 1, pct: -0.99 }, d7: null })).toBeNull();
  });

  it("exactly 1% counts", () => {
    expect(priceChangeView({ d30: { fromToman: 1, pct: -1 }, d7: null })?.text).toBe("۱٪ ارزان‌تر از ۳۰ روز پیش");
  });
});

describe("change30View (catalogue card)", () => {
  it("compact text and the same 1% rule", () => {
    expect(change30View(-12.5)?.shortText).toBe("۱۲٫۵٪ ارزان‌تر");
    expect(change30View(2)?.shortText).toBe("۲٪ گران‌تر");
    expect(change30View(0.4)).toBeNull();
    expect(change30View(null)).toBeNull();
    expect(change30View(undefined)).toBeNull();
    expect(change30View(Number.NaN)).toBeNull();
  });
});
