// Price-change badge of a part (GET /api/parts/<id> `priceChange`, list items
// `change30Pct`). Pure helpers: nothing here touches `window`.
import { faParts } from "@/lib/fa/parts";
import { toFaDigits } from "@/lib/format";
import type { PriceChange } from "@/lib/view-types";

/** Changes smaller than this (in %, absolute) are noise: no badge. */
export const MIN_CHANGE_PCT = 1;

export type PriceChangeView = {
  /** cheaper now = good news (ok colours), pricier = warn colours */
  tone: "cheaper" | "pricier";
  /** comparison window in days */
  days: 7 | 30;
  /** rounded to 1 decimal, absolute, Persian digits: «۴٫۲» */
  pctText: string;
  /** «۴٫۲٪ ارزان‌تر از ۳۰ روز پیش» */
  text: string;
  /** «۴٫۲٪ ارزان‌تر» (catalogue cards) */
  shortText: string;
  /** «نسبت به ۳۰ روز پیش» */
  title: string;
};

function pctFa(abs: number): string {
  const r = Math.round(abs * 10) / 10;
  return toFaDigits(String(r).replace(".", "٫"));
}

function view(pct: number | null | undefined, days: 7 | 30): PriceChangeView | null {
  if (typeof pct !== "number" || !Number.isFinite(pct) || Math.abs(pct) < MIN_CHANGE_PCT) return null;
  const cheaper = pct < 0;
  const p = pctFa(Math.abs(pct));
  const d = toFaDigits(days);
  return {
    tone: cheaper ? "cheaper" : "pricier",
    days,
    pctText: p,
    text: cheaper ? faParts.change.cheaper(p, d) : faParts.change.pricier(p, d),
    shortText: cheaper ? faParts.change.cheaperShort(p) : faParts.change.pricierShort(p),
    title: faParts.change.shortTitle(d),
  };
}

/** Part page: the 30-day change, else the 7-day one; null = show nothing
 *  (missing data or |change| < 1%). */
export function priceChangeView(change: PriceChange | null | undefined): PriceChangeView | null {
  if (!change) return null;
  const w = change.d30 ?? change.d7;
  return view(w?.pct, change.d30 ? 30 : 7);
}

/** Catalogue card: the 30-day change from `change30Pct`. */
export function change30View(pct: number | null | undefined): PriceChangeView | null {
  return view(pct, 30);
}
