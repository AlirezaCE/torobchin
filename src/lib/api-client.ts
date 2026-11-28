// Browser-side calls to the Django backend through the same-origin `/api`
// rewrite (next.config.ts). Kept apart from api.ts, which is server-only: it
// reads next/headers to forward the visitor's IP and talks to API_ORIGIN.
import { invalidDetail } from "@/lib/invalid-reason";
import type {
  AlternativesResponse,
  BuildPartsMap,
  BuildRequest,
  Category,
  CustomBuildResponse,
  InvalidReason,
  SwapCategory,
} from "@/lib/view-types";

/** A non-2xx answer (400 = a part is unknown / no longer priced / incompatible, 429 = rate limited).
 *  A part-set 400 `{"error":"invalid","reason":…,"part":…}` fills `reason` / `part`. */
export class ClientApiError extends Error {
  status: number;
  reason: InvalidReason | null;
  part: Category | null;
  constructor(status: number, message: string, detail: { reason?: InvalidReason | null; part?: Category | null } = {}) {
    super(message);
    this.status = status;
    this.reason = detail.reason ?? null;
    this.part = detail.part ?? null;
  }
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    let detail: ReturnType<typeof invalidDetail> = { reason: null, part: null };
    if (res.status === 400) {
      try {
        detail = invalidDetail(await res.json());
      } catch {
        // not JSON: no detail
      }
    }
    throw new ClientApiError(res.status, `POST ${path} -> ${res.status}`, detail);
  }
  return (await res.json()) as T;
}

/** POST /api/build/alternatives — parts of `category` that fit the rest of `parts`. */
export function fetchAlternatives(
  request: BuildRequest,
  parts: BuildPartsMap,
  category: SwapCategory,
  signal?: AbortSignal,
): Promise<AlternativesResponse> {
  return postJson<AlternativesResponse>("/api/build/alternatives", { request, parts, category }, signal);
}

/** POST /api/build/custom — the «سیستم شخصی‌سازی‌شده» card for a complete part set. */
export function fetchCustomBuild(
  request: BuildRequest,
  parts: BuildPartsMap,
  signal?: AbortSignal,
): Promise<CustomBuildResponse> {
  return postJson<CustomBuildResponse>("/api/build/custom", { request, parts }, signal);
}
