// /admin «به‌روزرسانی قیمت‌ها»: types of GET /api/health and
// GET /api/admin/price-runs plus the pure formatting helpers (unit-tested).
import { faAdmin } from "@/lib/fa/admin";
import { toFaDigits } from "@/lib/format";

export type PriceRun = {
  id: number;
  startedAt: string;
  finishedAt: string | null;
  trigger: string;
  searches: number;
  failed: number;
  missed: number;
  created: number;
  updated: number;
  pruned: number;
  /** 0 ok, 4 too many failed searches, 1 crashed, 143 stopped; null = running */
  exitCode: number | null;
  note: string;
  running: boolean;
};

export type PriceRunsPage = { rows: PriceRun[]; total: number; offset: number; limit: number };

export type PriceHealth = {
  pricedProducts: number;
  totalProducts: number;
  /** 0..1 */
  coverage: number;
  coverageLow: boolean;
  oldestValidPriceAgeHours: number | null;
  lastPriceRun?: PriceRun | null;
};

export const RUNS_PAGE_SIZE = 10;

const t = faAdmin.prices;

/** «۲۶ آبان ۱۴۰۵، ۱۴:۳۰» — Jalali date, Tehran wall-clock time. */
export function formatTehran(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
      timeZone: "Asia/Tehran",
      dateStyle: "medium",
      timeStyle: "short",
      hour12: false,
    }).format(d);
  } catch {
    return iso;
  }
}

/** Run length: «۴۵ ثانیه», «۴ دقیقه و ۱۲ ثانیه», «۲ ساعت و ۵ دقیقه»; running / unknown -> «—» / running label. */
export function formatDuration(startedAt: string, finishedAt: string | null, running = false): string {
  if (!finishedAt) return running ? t.running : "—";
  const secs = Math.round((Date.parse(finishedAt) - Date.parse(startedAt)) / 1000);
  if (!Number.isFinite(secs) || secs < 0) return "—";
  if (secs < 60) return t.durationSeconds(toFaDigits(secs));
  const mins = Math.floor(secs / 60);
  if (mins < 60) {
    const s = secs % 60;
    return s === 0 ? t.durationMinutes(toFaDigits(mins)) : t.durationMinutesSeconds(toFaDigits(mins), toFaDigits(s));
  }
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m === 0 ? t.durationHours(toFaDigits(h)) : t.durationHoursMinutes(toFaDigits(h), toFaDigits(m));
}

/** «۲۰ ساعت پیش» / «۳ روز پیش» / «کمتر از یک ساعت پیش»; null -> «قیمت معتبری وجود ندارد». */
export function formatPriceAge(hours: number | null): string {
  if (hours === null || !Number.isFinite(hours)) return t.oldestNone;
  if (hours < 1) return t.ago(t.lessThanHour);
  if (hours < 48) return t.ago(t.hours(toFaDigits(Math.floor(hours))));
  return t.ago(t.days(toFaDigits(Math.floor(hours / 24))));
}

/** «۸۹٪»-style whole percent of a 0..1 coverage (never rounds 99.6 up to 100). */
export function coveragePercent(coverage: number): number {
  return Math.min(100, Math.max(0, Math.floor(coverage * 100)));
}

export function triggerLabel(trigger: string): string {
  return t.triggers[trigger] ?? trigger;
}

/** «موفق (۰)» / «در حال اجرا». */
export function exitLabel(run: Pick<PriceRun, "exitCode" | "running">): string {
  if (run.exitCode === null) return run.running ? t.running : t.exitOther;
  return t.exit(toFaDigits(run.exitCode), t.exitLabels[run.exitCode] ?? t.exitOther);
}

/** offset of page links: previous (newer) / next (older), null at the ends. */
export function pageOffsets(offset: number, limit: number, total: number): { newer: number | null; older: number | null } {
  return {
    newer: offset > 0 ? Math.max(0, offset - limit) : null,
    older: offset + limit < total ? offset + limit : null,
  };
}

/** ?runs=<offset> -> a safe non-negative integer. */
export function parseRunsOffset(raw: string | string[] | undefined): number {
  const s = Array.isArray(raw) ? raw[0] : raw;
  const n = s !== undefined && /^\d{1,7}$/.test(s) ? Number(s) : 0;
  return n - (n % RUNS_PAGE_SIZE);
}
