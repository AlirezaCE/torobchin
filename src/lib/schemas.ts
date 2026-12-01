import { z } from "zod";
import { WORKLOAD_ID_RE, parsePartsParam, parseRam, parseTarget } from "@/lib/build-query";
import { BUDGET_MAX_M, BUDGET_MIN_M, clampBudgetM } from "@/lib/budget";

// Frontend-side schemas: the /build page parses its URL query here (budget in
// MILLIONS). Request-body validation for /api/build etc. moved to the Django
// backend (backend/core/schemas.py).
export const ResSchema = z.enum(["1080p", "1440p"]);
export const WorkloadIdSchema = z.string().regex(WORKLOAD_ID_RE);

// Query version for /build page: budget in MILLIONS.
// A bare /build?budget=80 link keeps its legacy meaning (a Warzone build), but a
// link that names apps and no games must not silently gain Warzone: then the
// missing `games` is read as "none". (The home form always writes `games=`.)
const _hasListValue = (v: unknown): boolean =>
  (Array.isArray(v) ? v[0] : v) !== undefined &&
  String(Array.isArray(v) ? v[0] : v)
    .split(",")
    .filter(Boolean).length > 0;

export const BuildQuerySchema = z.preprocess((sp) => {
  if (sp && typeof sp === "object" && !Array.isArray(sp)) {
    const q = sp as Record<string, unknown>;
    if (!_hasListValue(q.games) && _hasListValue(q.apps)) return { ...q, games: "" };
    // a daily-jobs link has no games (and no default Warzone)
    if ((Array.isArray(q.usage) ? q.usage[0] : q.usage) === "daily" && q.games === undefined) return { ...q, games: "" };
  }
  return sp;
}, z.object({
  // any finite number is brought into the scale (old links, hand-typed URLs);
  // only garbage ("abc", missing) is rejected
  budget: z.coerce.number().refine(Number.isFinite).transform((v) => clampBudgetM(v, BUDGET_MIN_M, BUDGET_MAX_M)),
  games: z.string().transform((s) => s.split(",").filter(Boolean)).pipe(z.array(WorkloadIdSchema).max(3)).prefault("warzone"),
  apps: z.string().optional().transform((s) => (s ?? "").split(",").filter(Boolean)).pipe(z.array(WorkloadIdSchema).max(3)),
  res: ResSchema.default("1080p"),
  // same reading as parseHomeQuery (build-query.ts): an odd target/ram in a
  // hand-edited link falls back to the default instead of rejecting the page
  target: z.unknown().optional().transform((v) => parseTarget(Array.isArray(v) ? v[0] : v)),
  ram: z.unknown().optional().transform((v) => parseRam(Array.isArray(v) ? v[0] : v) ?? 16),
  ram32: z.enum(["0", "1"]).optional(),
  usage: z.enum(["gaming", "work", "daily"]).optional(),
  // a custom build (swapped parts): undefined = none, null = malformed link
  // (the page then shows the normal results with a notice, not an error)
  parts: z.unknown().optional().transform((v) => parsePartsParam(v)),
}));

/** A parsed /build query (budget in MILLIONS). */
export type BuildQuery = z.output<typeof BuildQuerySchema>;
