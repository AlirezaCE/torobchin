import { faTime } from "@/lib/fa/common";

const FA = "۰۱۲۳۴۵۶۷۸۹";

// Persian/Arabic digits -> ASCII (moved here from the old src/lib/normalize.ts)
export function normalizeDigits(s: string): string {
  return s
    .replace(/[۰-۹]/g, (c) => String(c.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 0x0660));
}
export function toFaDigits(v: string | number): string {
  return String(v).replace(/[0-9]/g, (d) => FA[Number(d)]);
}
// Torob groups thousands with U+066B (٫). Example: 84290000 -> "۸۴٫۲۹۰٫۰۰۰"
export function groupThousands(n: number): string {
  return Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, "٫");
}
export function formatToman(n: number): string {
  return `${toFaDigits(groupThousands(n))} تومان`;
}
export function formatNumberFa(n: number): string {
  return toFaDigits(groupThousands(n));
}
// 80_000_000 -> "۸۰ میلیون", 74_800_000 -> "۷۴٫۸ میلیون"
export function formatMillions(n: number): string {
  const m = n / 1_000_000;
  const s = Number.isInteger(m) ? String(m) : m.toFixed(1).replace(/\.0$/, "");
  return `${toFaDigits(s.replace(".", "٫"))} میلیون`;
}
export function formatMillionsToman(n: number): string {
  return `${formatMillions(n)} تومان`;
}
/** Signed number with Persian digits: 12 -> "+۱۲", -5 -> "−۵" (U+2212), 0 -> "۰".
 *  `digits` = decimals kept (trailing zeros dropped): 3.5 -> "+۳٫۵". */
export function formatSignedFa(n: number, digits = 0): string {
  const f = 10 ** digits;
  const r = Math.round(Math.abs(n) * f) / f;
  if (r === 0) return toFaDigits(0);
  const s = toFaDigits(String(r).replace(".", "٫"));
  return n > 0 ? `+${s}` : `−${s}`;
}
/** Signed money change: 12_000_000 -> "+۱۲ میلیون", -5_400_000 -> "−۵٫۴ میلیون",
 *  450_000 -> "+۴۵۰ هزار"; under 1000 toman (or 0) -> null = «no change». */
export function formatDeltaToman(n: number): string | null {
  const abs = Math.abs(n);
  if (abs < 1000) return null;
  const sign = n > 0 ? "+" : "−";
  if (abs < 999_500) return `${sign}${toFaDigits(Math.round(abs / 1000))} هزار`;
  return `${sign}${formatMillions(abs)}`;
}
export function formatDecimalFa(n: number, digits = 2): string {
  return toFaDigits(n.toFixed(digits).replace(".", "٫"));
}
export function relativeTimeFa(date: Date, now = new Date()): string {
  const diffMs = now.getTime() - date.getTime();
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 1) return faTime.justNow;
  if (minutes < 60) return faTime.minutesAgo(toFaDigits(minutes));
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return faTime.hoursAgo(toFaDigits(hours));
  const days = Math.floor(hours / 24);
  return faTime.daysAgo(toFaDigits(days));
}
