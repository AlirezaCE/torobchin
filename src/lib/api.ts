// Server-side helper for calling the Django backend (API_ORIGIN, default
// http://127.0.0.1:8000). Client components keep using relative /api/* URLs —
// next.config.ts rewrites proxy those to the same origin in dev/prod.
import { z } from "zod";
import { forwardedForHeaders } from "@/lib/forwarded";
import type {
  BuildPartsMap,
  BuildRequest,
  BuildResponse,
  CustomBuildResponse,
  MetaResponse,
  UpgradeRequest,
  UpgradeResponse,
} from "@/lib/view-types";

const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

/** Default time budget of one backend call. */
export const DEFAULT_TIMEOUT_MS = 8_000;
/** /api/build and /api/upgrade search many combinations. */
export const HEAVY_TIMEOUT_MS = 20_000;
/** Shared, non-user-specific data (meta, filters, parts lists). */
export const SHARED_REVALIDATE_S = 300;

export class ApiError extends Error {
  status: number;
  /** the parsed JSON error body, when there was one (e.g. a 400 `reason` / `part`) */
  body: unknown;
  constructor(status: number, message: string, body: unknown = null) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

export type FetchOptions = {
  method?: "GET" | "POST";
  body?: unknown;
  headers?: Record<string, string>;
  /** seconds; set for shared data. Omitted = no-store (per-request data). */
  revalidate?: number;
  timeoutMs?: number;
  /** forward the browser IP (C4). Default: true for no-store calls; cached
   *  calls never forward it (it would split the cache key per visitor). */
  forwardIp?: boolean;
};

/** X-Forwarded-For for the current browser request. Outside a request scope
 *  (sitemap at build time, tests) there is nothing to forward. */
async function incomingForwardHeaders(): Promise<Record<string, string>> {
  if (typeof window !== "undefined") return {};
  try {
    const { headers } = await import("next/headers");
    const h = await headers();
    return forwardedForHeaders((name) => h.get(name));
  } catch (err) {
    // let Next's own control-flow errors (dynamic-usage bailout) through
    const { unstable_rethrow } = await import("next/navigation");
    unstable_rethrow(err);
    return {};
  }
}

export async function fetchJson<T>(path: string, opts: FetchOptions = {}): Promise<T> {
  const { method = "GET", body, revalidate, timeoutMs = DEFAULT_TIMEOUT_MS } = opts;
  const cached = revalidate !== undefined;
  const forward = (opts.forwardIp ?? true) && !cached ? await incomingForwardHeaders() : {};
  const init: RequestInit = {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...forward,
      ...opts.headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(timeoutMs),
    ...(cached ? { next: { revalidate } } : { cache: "no-store" as RequestCache }),
  };
  let res: Response;
  try {
    res = await fetch(`${API_ORIGIN}${path}`, init);
  } catch (err) {
    if (err instanceof Error && (err.name === "TimeoutError" || err.name === "AbortError")) {
      throw new ApiError(504, `${method} ${path} -> timeout after ${timeoutMs}ms`);
    }
    throw err;
  }
  if (!res.ok) {
    let detail = "";
    let body: unknown = null;
    try {
      body = await res.json();
      detail = JSON.stringify(body);
    } catch {
      // ignore body parse errors
    }
    throw new ApiError(res.status, `${method} ${path} -> ${res.status} ${detail}`, body);
  }
  return (await res.json()) as T;
}

export function apiPost<T>(path: string, body: unknown, opts: Omit<FetchOptions, "method" | "body"> = {}): Promise<T> {
  return fetchJson<T>(path, { ...opts, method: "POST", body });
}

// --- light top-level shape checks (a wrong backend/API_ORIGIN fails loudly
// here instead of deep inside a component) ---------------------------------

const MetaShape = z
  .object({ games: z.array(z.unknown()), gameTiers: z.array(z.unknown()), cpus: z.array(z.unknown()), gpuChips: z.array(z.unknown()) })
  .passthrough();

const BuildShape = z
  .object({
    input: z.object({}).passthrough(),
    dataStatus: z.object({}).passthrough(),
    cards: z.array(z.unknown()),
    chart: z.object({ points: z.array(z.unknown()), marks: z.array(z.unknown()) }).passthrough(),
    explainToken: z.string(),
  })
  .passthrough();

function checkShape<T>(shape: z.ZodTypeAny, data: unknown, what: string): T {
  if (!shape.safeParse(data).success) throw new ApiError(502, `${what}: unexpected response shape`);
  return data as T;
}

/** GET /api/meta — shared, cached for 5 minutes. */
export async function getMeta(): Promise<MetaResponse> {
  const data = await fetchJson<unknown>("/api/meta", { revalidate: SHARED_REVALIDATE_S });
  return checkShape<MetaResponse>(MetaShape, data, "/api/meta");
}

/** POST /api/build — per request, never cached. */
export async function postBuild(request: BuildRequest): Promise<BuildResponse> {
  const data = await apiPost<unknown>("/api/build", request, { timeoutMs: HEAVY_TIMEOUT_MS });
  return checkShape<BuildResponse>(BuildShape, data, "/api/build");
}

const CustomShape = z
  .object({ card: z.object({ id: z.literal("custom"), parts: z.array(z.unknown()) }).passthrough(), explainToken: z.string() })
  .passthrough();

/** POST /api/build/custom (server side: the /build page with `parts=`).
 *  400 = an unknown / no longer priced / incompatible part. */
export async function postCustomBuild(request: BuildRequest, parts: BuildPartsMap): Promise<CustomBuildResponse> {
  const data = await apiPost<unknown>("/api/build/custom", { request, parts }, { timeoutMs: HEAVY_TIMEOUT_MS });
  return checkShape<CustomBuildResponse>(CustomShape, data, "/api/build/custom");
}

/** POST /api/upgrade — per request, never cached. */
export function postUpgrade(request: UpgradeRequest): Promise<UpgradeResponse> {
  return apiPost<UpgradeResponse>("/api/upgrade", request, { timeoutMs: HEAVY_TIMEOUT_MS });
}
