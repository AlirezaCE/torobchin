// Budget scale of the build and upgrade forms, in MILLION toman.
//
// Calibrated on real Torob prices (2026-11-24): the cheapest possible build is
// about 154M — an RTX 3050 at 70M is the least expensive new GPU that has a
// price — and a top build (RTX 5080 581M + Ryzen 9 + 32 GB DDR5 126M + …) is
// about 900M. With the old 20–400M scale every budget under 154M was "no
// result" (the 80M default included) and the two fastest cards never fit.
// The backend mirrors these numbers in core/budget.py — keep both in sync.

export const BUDGET_MIN_M = 150;
export const BUDGET_MAX_M = 1000;
export const BUDGET_DEFAULT_M = 200;

/** Money for replacing parts on the upgrade page (a GPU step starts at ~70M). */
export const UPGRADE_BUDGET_MIN_M = 5;
export const UPGRADE_BUDGET_MAX_M = 1000;
export const UPGRADE_BUDGET_DEFAULT_M = 100;

/** Bring a budget (million toman) into [min, max]; NaN stays NaN. */
export function clampBudgetM(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return value;
  return Math.min(max, Math.max(min, Math.round(value)));
}

// ---- Non-linear budget slider (home form only) ------------------------------
// Most real budgets sit between 150M and 400M, so that part gets most of the
// track: 150–400M in 5M steps (positions 0–50, 62.5% of the track), then
// 400–1000M in 20M steps (positions 50–80). Only the SLIDER POSITION is
// non-linear — the value is still a budget in million toman (URL, presets and
// the default stay the same). The upgrade slider stays linear.

export const BUDGET_SCALE_KNEE_M = 400;
const LOW_STEP_M = 5;
const HIGH_STEP_M = 20;
const KNEE_POS = (BUDGET_SCALE_KNEE_M - BUDGET_MIN_M) / LOW_STEP_M; // 50
export const BUDGET_SLIDER_MAX_POS = KNEE_POS + (BUDGET_MAX_M - BUDGET_SCALE_KNEE_M) / HIGH_STEP_M; // 80

/** Slider position (0..80) -> budget in million toman, on the 5M / 20M grid. */
export function budgetFromSliderPos(pos: number): number {
  const p = Math.min(BUDGET_SLIDER_MAX_POS, Math.max(0, Math.round(Number.isFinite(pos) ? pos : 0)));
  return p <= KNEE_POS ? BUDGET_MIN_M + p * LOW_STEP_M : BUDGET_SCALE_KNEE_M + (p - KNEE_POS) * HIGH_STEP_M;
}

/** Budget (million toman, any value) -> nearest slider position (0..80). */
export function sliderPosFromBudget(budgetM: number): number {
  const m = Math.min(BUDGET_MAX_M, Math.max(BUDGET_MIN_M, Number.isFinite(budgetM) ? budgetM : BUDGET_DEFAULT_M));
  return m <= BUDGET_SCALE_KNEE_M
    ? Math.round((m - BUDGET_MIN_M) / LOW_STEP_M)
    : KNEE_POS + Math.round((m - BUDGET_SCALE_KNEE_M) / HIGH_STEP_M);
}
