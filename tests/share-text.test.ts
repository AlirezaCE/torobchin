import { describe, expect, it } from "vitest";
import { partsListText } from "@/lib/share-text";

describe("partsListText", () => {
  const parts = [
    { category: "cpu", name: "Core i5-12400F (باکس)", priceToman: 8_500_000 },
    { category: "gpu", name: "RTX 4060", offerTitle: "  کارت گرافیک ایسوس RTX 4060  ", priceToman: 21_000_000 },
  ];

  it("one line per part, the total and the link", () => {
    const text = partsListText({ title: "به‌صرفه‌ترین", parts, totalToman: 29_500_000, url: "https://x.test/build?a=1" });
    expect(text.split("\n")).toEqual([
      "سیستم «به‌صرفه‌ترین» — ترب‌چین",
      "",
      "پردازنده: Core i5-12400F (باکس) — ۸٫۵۰۰٫۰۰۰ تومان",
      "کارت گرافیک: کارت گرافیک ایسوس RTX 4060 — ۲۱٫۰۰۰٫۰۰۰ تومان",
      "",
      "جمع کل: ۲۹٫۵۰۰٫۰۰۰ تومان",
      "لینک: https://x.test/build?a=1",
    ]);
  });

  it("omits the link line without a url and keeps unknown categories as is", () => {
    const text = partsListText({ title: "t", parts: [{ category: "fan", name: "n", priceToman: 1000 }], totalToman: 1000, url: null });
    expect(text).toContain("fan: n — ۱٫۰۰۰ تومان");
    expect(text).not.toContain("لینک");
  });
});
