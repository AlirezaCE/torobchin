// «۶٫۳ میلیون گران‌تر • ۳ فریم بیشتر»: how a recommendation card differs from
// the card the user currently has selected. Pure (unit-tested).
import { faBuild } from "@/lib/fa/build";
import { formatMillions, toFaDigits } from "@/lib/format";

/** The numbers of a card this comparison needs (a RecCard satisfies it). */
export type DeltaCard = {
  id: string;
  totalToman: number;
  score: number;
  scoreKind?: "index" | "daily";
  perGame: { fps: number }[];
};

export type CardDelta = {
  /** this card's price minus the reference's, toman */
  priceToman: number;
  /** "fps" = mean fps over the shared games (rounded); "score" = workload score. */
  metric: { kind: "fps" | "score"; value: number } | null;
};

/** Under 1000 toman counts as the same price (rounding noise). */
const SAME_PRICE_BELOW = 1000;

const meanFps = (c: DeltaCard): number | null =>
  c.perGame.length === 0 ? null : c.perGame.reduce((s, g) => s + g.fps, 0) / c.perGame.length;

/** null for the reference itself (nothing to compare). */
export function cardDelta(card: DeltaCard, reference: DeltaCard | null): CardDelta | null {
  if (!reference || reference.id === card.id) return null;
  const priceToman = card.totalToman - reference.totalToman;
  const scoreMode = card.scoreKind === "index" || card.scoreKind === "daily";
  if (scoreMode) {
    return { priceToman, metric: { kind: "score", value: Math.round(card.score) - Math.round(reference.score) } };
  }
  const a = meanFps(card);
  const b = meanFps(reference);
  if (a === null || b === null) return { priceToman, metric: null };
  return { priceToman, metric: { kind: "fps", value: Math.round(a) - Math.round(b) } };
}

/** «۶٫۳ میلیون» / «۴۵۰ هزار تومان» (an absolute price difference). */
export function priceAmountText(abs: number): string {
  return abs < 1_000_000 ? faBuild.delta.thousand(toFaDigits(Math.round(abs / 1000))) : formatMillions(abs);
}

function priceText(diff: number): string {
  const abs = Math.abs(diff);
  if (abs < SAME_PRICE_BELOW) return faBuild.delta.samePrice;
  const amount = priceAmountText(abs);
  return diff > 0 ? faBuild.delta.pricier(amount) : faBuild.delta.cheaper(amount);
}

function metricText(m: NonNullable<CardDelta["metric"]>): string | null {
  if (m.value === 0) return null; // «no change» says nothing
  const n = toFaDigits(Math.abs(m.value));
  const d = faBuild.delta;
  if (m.kind === "fps") return m.value > 0 ? d.moreFps(n) : d.lessFps(n);
  return m.value > 0 ? d.moreScore(n) : d.lessScore(n);
}

/** The one-line summary, or null when there is nothing to say (the selected card). */
export function cardDeltaText(card: DeltaCard, reference: DeltaCard | null): string | null {
  const d = cardDelta(card, reference);
  if (!d) return null;
  const parts = [priceText(d.priceToman)];
  const m = d.metric ? metricText(d.metric) : null;
  if (m) parts.push(m);
  return parts.join(" • ");
}
