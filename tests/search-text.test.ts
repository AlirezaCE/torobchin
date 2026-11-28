import { describe, expect, it } from "vitest";
import { matchesSearch, normalizeSearchText } from "@/lib/search-text";

describe("normalizeSearchText", () => {
  it("maps Arabic yeh / kaf to the Persian letters", () => {
    expect(normalizeSearchText("كاليبر")).toBe(normalizeSearchText("کالیبر"));
    expect(normalizeSearchText("ي")).toBe("ی");
    expect(normalizeSearchText("ك")).toBe("ک");
  });

  it("drops ZWNJ and tatweel", () => {
    expect(normalizeSearchText("می‌خواهم")).toBe("میخواهم");
    expect(normalizeSearchText("کـــد")).toBe("کد");
  });

  it("turns Persian and Arabic digits into ASCII", () => {
    expect(normalizeSearchText("فیفا ۲۴")).toBe("فیفا 24");
    expect(normalizeSearchText("فیفا ٢٤")).toBe("فیفا 24");
  });

  it("lower-cases Latin and collapses spaces", () => {
    expect(normalizeSearchText("  Call  OF Duty ")).toBe("call of duty");
  });
});

describe("matchesSearch", () => {
  it("finds a game typed with Arabic letters, ASCII or Persian digits and no ZWNJ", () => {
    expect(matchesSearch("کانتر استرایک ۲", "كانتر")).toBe(true);
    expect(matchesSearch("کانتر استرایک ۲", "استرایک 2")).toBe(true);
    expect(matchesSearch("کانتر استرایک 2", "استرایک ۲")).toBe(true);
    expect(matchesSearch("بازی‌های ویدیویی", "بازیهای")).toBe(true);
    expect(matchesSearch("بازی‌های ویدیویی", "بازي")).toBe(true);
  });

  it("an empty query matches everything, a different word does not", () => {
    expect(matchesSearch("وارزون", "")).toBe(true);
    expect(matchesSearch("وارزون", "  ")).toBe(true);
    expect(matchesSearch("وارزون", "فیفا")).toBe(false);
  });
});
