import { describe, expect, it } from "vitest";
import { cardDelta, cardDeltaText, type DeltaCard } from "@/lib/card-delta";

const game = (fps: number[]) => fps.map((f) => ({ fps: f }));
const card = (id: string, total: number, fps: number[], extra: Partial<DeltaCard> = {}): DeltaCard => ({
  id,
  totalToman: total,
  score: 0,
  perGame: game(fps),
  ...extra,
});

describe("cardDelta", () => {
  it("is null for the reference itself and without a reference", () => {
    const a = card("value", 200_000_000, [100]);
    expect(cardDelta(a, a)).toBeNull();
    expect(cardDelta(a, null)).toBeNull();
    expect(cardDeltaText(a, a)).toBeNull();
  });

  it("price and mean-fps difference for game builds", () => {
    const ref = card("value", 200_000_000, [100, 60]);
    const other = card("best", 206_300_000, [104, 64]);
    expect(cardDelta(other, ref)).toEqual({ priceToman: 6_300_000, metric: { kind: "fps", value: 4 } });
  });

  it("uses the score for app / daily builds", () => {
    const ref = card("value", 100_000_000, [], { scoreKind: "index", score: 80.4 });
    const other = card("best", 90_000_000, [], { scoreKind: "index", score: 95.6 });
    expect(cardDelta(other, ref)).toEqual({ priceToman: -10_000_000, metric: { kind: "score", value: 16 } });
  });

  it("has no fps metric when a side has no games", () => {
    expect(cardDelta(card("a", 2, []), card("b", 1, [50]))?.metric).toBeNull();
  });
});

describe("cardDeltaText", () => {
  it("renders «۶٫۳ میلیون گران‌تر • ۳ فریم بیشتر»", () => {
    const ref = card("value", 200_000_000, [100]);
    expect(cardDeltaText(card("best", 206_300_000, [103]), ref)).toBe("۶٫۳ میلیون گران‌تر • ۳ فریم بیشتر");
  });

  it("cheaper and fewer frames", () => {
    const ref = card("best", 210_000_000, [120]);
    expect(cardDeltaText(card("value", 200_000_000, [110]), ref)).toBe("۱۰ میلیون ارزان‌تر • ۱۰ فریم کمتر");
  });

  it("sub-million differences use «هزار تومان», tiny ones count as the same price", () => {
    const ref = card("a", 100_000_000, [50]);
    expect(cardDeltaText(card("b", 100_450_000, [50]), ref)).toBe("۴۵۰ هزار تومان گران‌تر");
    expect(cardDeltaText(card("b", 100_000_400, [50]), ref)).toBe("هم‌قیمت");
  });

  it("score wording for app builds", () => {
    const ref = card("a", 100_000_000, [], { scoreKind: "index", score: 50 });
    const other = card("b", 110_000_000, [], { scoreKind: "index", score: 58 });
    expect(cardDeltaText(other, ref)).toBe("۱۰ میلیون گران‌تر • ۸ امتیاز بیشتر");
  });
});
